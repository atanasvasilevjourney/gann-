"""Gann cycles, Square of Nine ladders, and projections for the terminal."""

from __future__ import annotations

from datetime import date, timedelta

from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.core.scaling import compute_unit_scale
from gann_astro_engine.core.types import PivotKind
from gann_astro_engine.data.market_loader import load_ohlcv
from gann_astro_engine.gann.gann_fan import project_rays, ray_price
from gann_astro_engine.gann.geometry_time import measure_swing
from gann_astro_engine.gann.square_of_nine import nearest_level_distance_pct, project_price_levels, project_time_windows
from gann_astro_engine.gann.time_cycles import cycle_dates_in_range, project_time_cycles
from gann_astro_engine.terminal.brief import _change_brief, _collect_changes

WATCH = "Watch point only. Confirm with price. This is not a trade call."


def geometry_price_unit(reference_price: float) -> float:
    """One tenth of the reference price, so a swing's price leg stays comparable across markets."""
    price = abs(float(reference_price))
    if price <= 0:
        raise ValueError("price must be positive")
    return price / 10.0


def select_fan_anchor(pivots: list, last_close: float) -> tuple[object, object | None, str] | None:
    """Fan from the latest swing that still contains the last close.

    A low holds while price stays at or above it, and a high holds while price
    stays at or below it. Once price breaks that pivot, the fan moves back to
    the previous opposite swing.
    """
    if not pivots:
        return None
    latest = pivots[-1]
    prior = pivots[-2] if len(pivots) >= 2 else None
    holds = (latest.kind == PivotKind.LOW and last_close >= latest.price) or (
        latest.kind == PivotKind.HIGH and last_close <= latest.price
    )
    if holds or prior is None:
        direction = "up" if latest.kind == PivotKind.LOW else "down"
        return latest, prior, direction
    direction = "up" if prior.kind == PivotKind.LOW else "down"
    return prior, latest, direction


def _market_context(symbol: str, when: date) -> dict | None:
    try:
        frame = load_ohlcv(symbol, start=when - timedelta(days=420), end=when, interval="1d")
    except Exception:
        return None
    if frame is None or frame.empty:
        return None
    pivots = detect_pivots(frame)
    last_close = float(frame["Close"].iloc[-1])
    last_date = frame.index[-1].date() if hasattr(frame.index[-1], "date") else when
    return {"frame": frame, "pivots": pivots, "last_close": last_close, "last_date": last_date}


def _anchor_from_market(market: dict, anchor_price: float | None, anchor_date: date | None) -> tuple[float, date, int]:
    frame = market["frame"]
    dates = [index.date() for index in frame.index]
    if anchor_price is not None and anchor_date is not None:
        index = dates.index(anchor_date) if anchor_date in dates else max(0, len(frame) - 1)
        return float(anchor_price), anchor_date, index
    if market["pivots"]:
        pivot = market["pivots"][-1]
        return float(pivot.price), pivot.date, int(pivot.index)
    return float(market["last_close"]), market["last_date"], len(frame) - 1


def _square_rows(anchor_price: float) -> list[dict]:
    rows = []
    for level in project_price_levels(anchor_price, turns=2):
        rows.append(
            {
                "angle_deg": level.angle_deg,
                "turn": level.turn,
                "direction": level.direction,
                "price": round(level.price, 4),
                "angle_class": level.angle_class.value,
            }
        )
    return rows


def _cycle_rows(anchor_date: date, start: date, end: date) -> list[dict]:
    targets = cycle_dates_in_range(project_time_cycles(anchor_date, max_days=730), start, end)
    rows = []
    for item in targets:
        if item.calendar != "calendar":
            continue
        rows.append(
            {
                "date": item.target_date.isoformat(),
                "bars_or_days": item.bars_or_days,
                "source": item.source,
                "calendar": item.calendar,
            }
        )
    return rows


def _square_time_rows(anchor_date: date, start: date, end: date) -> list[dict]:
    rows = []
    horizon = max(730, (end - anchor_date).days + 5)
    for item in project_time_windows(anchor_date, max_days=horizon, turns=16):
        if item.calendar != "calendar" or item.source != "square_of_nine":
            continue
        if start <= item.target_date <= end:
            rows.append(
                {
                    "date": item.target_date.isoformat(),
                    "bars_or_days": item.bars_or_days,
                    "angle_deg": item.angle_deg,
                    "source": item.source,
                }
            )
    return rows


def _geometry_rows(market: dict | None) -> dict | None:
    if not market or len(market["pivots"]) < 2:
        return None
    start, end = market["pivots"][-2], market["pivots"][-1]
    delta_bars = abs(end.index - start.index)
    delta_price = abs(end.price - start.price)
    if delta_bars <= 0 or delta_price <= 0:
        return None
    swing = measure_swing(delta_bars, delta_price, price_unit=geometry_price_unit(start.price))
    frame = market["frame"]
    projections = []
    for item in swing.projections:
        target_index = start.index + item.rounded_candles
        stamp = None
        if 0 <= target_index < len(frame):
            stamp = frame.index[target_index].date().isoformat()
        elif target_index >= len(frame):
            extra = target_index - (len(frame) - 1)
            stamp = (market["last_date"] + timedelta(days=extra)).isoformat()
        projections.append(
            {
                "multiple": item.multiple,
                "candles": round(item.candles, 2),
                "rounded_candles": item.rounded_candles,
                "date": stamp,
            }
        )
    return {
        "start_date": start.date.isoformat(),
        "end_date": end.date.isoformat(),
        "start_price": start.price,
        "end_price": end.price,
        "delta_bars": delta_bars,
        "delta_price": round(delta_price, 4),
        "distance": round(swing.distance, 4),
        "angle_deg": round(swing.angle_deg, 2),
        "projections": projections,
        "watch": WATCH,
    }


def _fan_rows(market: dict | None) -> dict:
    if not market:
        return {}
    selected = select_fan_anchor(market["pivots"], market["last_close"])
    if selected is None:
        return {}
    anchor, other, direction = selected
    frame = market["frame"]
    other_index = int(other.index) if other is not None else len(frame) - 1
    unit = compute_unit_scale(
        frame,
        mode="swing_velocity",
        anchor_index=int(anchor.index),
        other_index=other_index,
    )
    rays = project_rays(int(anchor.index), float(anchor.price), direction, unit)
    return {ray.name: round(ray_price(ray, len(frame) - 1), 4) for ray in rays}


def _combined(when: date, span_days: int, gann_dates: list[dict]) -> list[dict]:
    start = when - timedelta(days=3)
    end = when + timedelta(days=span_days)
    astro = [_change_brief(event, when) for event in _collect_changes(start, end)]
    rows = []
    seen: set[str] = set()
    for item in gann_dates:
        day = item["date"]
        if day in seen:
            continue
        seen.add(day)
        nearby = [
            change["title"]
            for change in astro
            if abs((date.fromisoformat(change["date"]) - date.fromisoformat(day)).days) <= 1
        ]
        rows.append(
            {
                "date": day,
                "gann": item.get("label") or item.get("source") or "Gann cycle",
                "astro": nearby,
                "watch": WATCH,
            }
        )
    return rows


def gann_payload(
    when: date | None = None,
    symbol: str = "SPY",
    anchor_price: float | None = None,
    anchor_date: date | None = None,
    span_days: int = 90,
    load_market: bool = True,
) -> dict:
    """Project Gann geometry from an anchor and mark dates that sit near astro cycle changes."""
    when = when or date.today()
    span_days = max(14, min(int(span_days), 180))
    market = _market_context(symbol, when) if load_market else None
    if market:
        price, day, anchor_index = _anchor_from_market(market, anchor_price, anchor_date)
        last_close = market["last_close"]
    else:
        if anchor_price is None or anchor_date is None:
            raise ValueError("Provide an anchor price and anchor date when market data is unavailable")
        price, day, anchor_index = float(anchor_price), anchor_date, 0
        last_close = float(anchor_price)

    start = when - timedelta(days=3)
    end = when + timedelta(days=span_days)
    squares = _square_rows(price)
    levels = project_price_levels(price, turns=2)
    nearest, distance = nearest_level_distance_pct(last_close, levels)
    cycles = _cycle_rows(day, start, end)
    square_time = _square_time_rows(day, start, end)
    geometry = _geometry_rows(market)
    labeled = (
        [{"date": item["date"], "label": f"{item['source']} {item['bars_or_days']}d", "source": item["source"]} for item in cycles]
        + [{"date": item["date"], "label": f"Square of Nine {item['angle_deg']:.0f}°", "source": "square_of_nine"} for item in square_time]
    )
    if geometry:
        labeled.extend(
            {"date": item["date"], "label": f"Geometric x{item['multiple']}", "source": "geometry"}
            for item in geometry["projections"]
            if item["date"] and start.isoformat() <= item["date"] <= end.isoformat()
        )
    labeled.sort(key=lambda item: item["date"])
    reference = last_close
    nearby_squares = [
        row for row in squares if reference * 0.88 <= row["price"] <= reference * 1.12
    ] or squares[:12]
    return {
        "date": when.isoformat(),
        "symbol": symbol,
        "anchor_price": price,
        "anchor_date": day.isoformat(),
        "last_close": None if market is None else round(last_close, 4),
        "market": market is not None,
        "square_of_nine": squares,
        "nearby_square": nearby_squares,
        "nearest_square": {
            "price": None if nearest is None else round(nearest.price, 4),
            "angle_deg": None if nearest is None else nearest.angle_deg,
            "direction": None if nearest is None else nearest.direction,
            "distance_pct": None if nearest is None else round(distance, 3),
            "watch": WATCH,
        },
        "cycles": cycles,
        "square_time": square_time,
        "geometry": geometry,
        "gann_fan": _fan_rows(market),
        "combined": _combined(when, span_days, labeled),
        "note": "Gann cycles, Square of Nine levels, and geometric projections are timing and price maps. They are watch points, not trade calls.",
    }
