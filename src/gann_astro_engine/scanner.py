"""End-to-end scan, levels, and report export helpers."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.cycles import detect_cycle_events
from gann_astro_engine.astro.ephemeris import longitude_table, snapshot
from gann_astro_engine.astro.price_lines import composite_price_lines, planetary_price_lines
from gann_astro_engine.config import load_config
from gann_astro_engine.confluence.scorer import score_range
from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.core.scaling import compute_unit_scale
from gann_astro_engine.core.types import ConfluenceEvent, PivotKind
from gann_astro_engine.data.market_loader import load_ohlcv
from gann_astro_engine.gann.gann_fan import project_rays, ray_price
from gann_astro_engine.gann.square_of_nine import project_price_levels


def _cfg():
    return load_config()


def scan_symbol(
    symbol: str,
    start: date,
    forecast_end: date,
    interval: str = "1d",
) -> tuple[pd.DataFrame, list, list[ConfluenceEvent]]:
    cfg = _cfg()
    pivot_cfg = cfg.get("pivots", {})
    aspect_cfg = cfg.get("aspects", {})

    today = date.today()
    hist_end = min(forecast_end, today)
    df = load_ohlcv(symbol, start=start, end=hist_end, interval=interval)
    pivots = detect_pivots(
        df,
        atr_period=int(pivot_cfg.get("atr_period", 14)),
        min_swing_atr=float(pivot_cfg.get("min_swing_atr", 3.0)),
        left_bars=int(pivot_cfg.get("left_bars", 5)),
        right_bars=int(pivot_cfg.get("right_bars", 5)),
    )

    astro_end = forecast_end
    table = longitude_table(start, astro_end, hour_utc=0)
    aspects = detect_aspects(
        start,
        astro_end,
        inner_orb=float(aspect_cfg.get("inner_orb_deg", 1.0)),
        outer_orb=float(aspect_cfg.get("outer_orb_deg", 0.5)),
        table=table,
    )
    cycles = detect_cycle_events(table=table)
    events = score_range(
        symbol=symbol,
        df=df,
        pivots=pivots,
        start=start,
        end=forecast_end,
        aspects=aspects,
        cycle_events=cycles,
        longitude_table=table,
    )
    return df, pivots, events


def export_scan(events: list[ConfluenceEvent], pivots_by_symbol: dict, reports_dir: Path) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    calendar_path = reports_dir / "confluence_calendar_2027.csv"
    levels_path = reports_dir / "levels.json"

    rows = [event.model_dump(mode="json") for event in events]
    pd.DataFrame(rows).to_csv(calendar_path, index=False)

    payload = {
        "generated_on": date.today().isoformat(),
        "pivots": {
            symbol: [p.model_dump(mode="json") for p in pivots]
            for symbol, pivots in pivots_by_symbol.items()
        },
        "top_events": [
            event.model_dump(mode="json")
            for event in sorted(events, key=lambda e: e.score, reverse=True)[:100]
        ],
    }
    levels_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return calendar_path, levels_path


def compute_levels(symbol: str, anchor_price: float, anchor_date: date, as_of: date | None = None) -> dict:
    as_of = as_of or date.today()
    df = load_ohlcv(symbol, start=anchor_date - timedelta(days=40), end=as_of)
    # Locate anchor bar if present, else use last bar
    dates = [pd.Timestamp(idx).date() for idx in df.index]
    if anchor_date in dates:
        anchor_index = dates.index(anchor_date)
    else:
        anchor_index = max(0, len(df) - 1)

    unit = compute_unit_scale(
        df,
        mode="swing_velocity",
        anchor_index=anchor_index,
        other_index=len(df) - 1,
    )
    last_close = float(df["Close"].iloc[-1])
    direction = "up" if last_close >= anchor_price else "down"
    rays = project_rays(anchor_index, anchor_price, direction, unit)
    fan_prices = {ray.name: round(ray_price(ray, len(df) - 1), 4) for ray in rays}

    snap = snapshot(as_of)
    geo = snap["geocentric"]
    lines = planetary_price_lines(geo, last_close)
    composites = composite_price_lines(geo, last_close)
    squares = project_price_levels(anchor_price, turns=2)

    return {
        "symbol": symbol,
        "as_of": as_of.isoformat(),
        "anchor_price": anchor_price,
        "anchor_date": anchor_date.isoformat(),
        "last_close": last_close,
        "unit_scale": unit,
        "square_of_nine": [level.model_dump() for level in squares],
        "gann_fan": fan_prices,
        "planetary_price_lines": [line.model_dump() for line in lines],
        "composite_price_lines": [line.model_dump() for line in composites],
        "pivot_kind_hint": PivotKind.LOW.value if direction == "up" else PivotKind.HIGH.value,
    }
