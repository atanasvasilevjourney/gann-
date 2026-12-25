"""Price-chart payloads for indices, commodities, FX, and crypto."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from gann_astro_engine.astro.ascendant import project_ascendant_milestones
from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.cycles import detect_cycle_events
from gann_astro_engine.astro.degree_price import planetary_degree_levels
from gann_astro_engine.astro.ephemeris import longitude_table, moon_distance_km, snapshot
from gann_astro_engine.astro.price_lines import planetary_price_lines
from gann_astro_engine.astro.vibration import find_vibration_repeats
from gann_astro_engine.confluence.scorer import score_range
from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.core.scaling import compute_unit_scale, scale_factor
from gann_astro_engine.core.types import PivotKind
from gann_astro_engine.data.market_loader import load_ohlcv
from gann_astro_engine.technical.calendar_pivots import calendar_pivots
from gann_astro_engine.technical.trend import snapshot_trend
from gann_astro_engine.gann.ellipse import build_ellipse, convert_bars
from gann_astro_engine.gann.gann_box import project_boxes
from gann_astro_engine.gann.gann_fan import FAN_RATIOS, project_rays, ray_price
from gann_astro_engine.gann.geometry_time import DEFAULT_TIME_UNIT, measure_swing
from gann_astro_engine.terminal.data import DEMO_PROFILE
from gann_astro_engine.gann.square_of_nine import project_price, project_price_levels
from gann_astro_engine.gann.time_cycles import cycle_dates_in_range, project_time_cycles
from gann_astro_engine.terminal.gann import geometry_price_unit, select_fan_anchor

WATCH = "Watch point only. Confirm with price. This is not a trade call."
_ASCENDANT_CACHE: dict[str, dict] = {}

MARKET_GROUPS = {
    "indices": ("SPY", "QQQ", "IWM", "US100", "US500", "US30", "NVDA"),
    "commodities": ("GOLD", "SILVER"),
    "fx": ("EURUSD", "GBPUSD", "AUDUSD", "USDJPY"),
    "crypto": ("BTC", "ETH"),
}

GROUP_LABELS = {
    "indices": "Indices",
    "commodities": "Commodities",
    "fx": "FX",
    "crypto": "Crypto",
}

CYCLE_LABELS = {
    "new_moon": "New moon",
    "full_moon": "Full moon",
    "solar_eclipse": "Solar eclipse",
    "solar_eclipse_partial": "Partial solar eclipse",
    "lunar_eclipse": "Lunar eclipse",
    "lunar_eclipse_partial": "Partial lunar eclipse",
}


def markets_payload() -> dict:
    return {
        "groups": {key: list(symbols) for key, symbols in MARKET_GROUPS.items()},
        "labels": GROUP_LABELS,
        "note": "Charts map Gann geometry and astro timing on each market. They are watch points, not trade calls.",
    }


def chart_square_scale(anchor_price: float, band_low: float, band_high: float) -> float:
    """Pick a power-of-ten Square of Nine scale so several angles land inside the chart."""
    span = max(band_high - band_low, 1e-9)
    scale = scale_factor(anchor_price)

    def step(current: float) -> float:
        return abs(project_price(anchor_price, 45.0, direction="up", scale=current) - anchor_price)

    while step(scale) > span / 5.0 and scale < 1e7:
        scale *= 10.0
    while step(scale) < span / 28.0 and scale > 1e-6:
        scale /= 10.0
    return scale


def chart_degree_modulus(reference_price: float, span: float) -> float:
    """Spread degree-price blocks across the visible chart instead of one tight price band."""
    target = max(span * 0.45, abs(reference_price) * 0.02, 1e-6)
    exponent = math.floor(math.log10(target))
    base = 10 ** exponent
    for multiple in (1.0, 2.0, 5.0, 10.0):
        candidate = multiple * base
        if candidate >= target * 0.6:
            return candidate
    return 10.0 * base


def _square_rows(anchor_price: float, band_low: float, band_high: float, scale: float) -> list[dict]:
    span = max(band_high - band_low, 1e-9)
    turns = 2
    rows: list[dict] = []
    while turns <= 10:
        rows = [
            {
                "price": round(level.price, 6),
                "angle_deg": level.angle_deg,
                "direction": level.direction,
                "angle_class": level.angle_class.value,
                "scale": scale,
            }
            for level in project_price_levels(anchor_price, turns=turns, scale=scale)
            if level.angle_class.value in {"CARDINAL", "DIAGONAL"} and band_low <= level.price <= band_high
        ]
        if rows:
            prices = [item["price"] for item in rows]
            if min(prices) <= band_low + span * 0.2 and max(prices) >= band_high - span * 0.2:
                break
        turns += 1
    rows.sort(key=lambda item: item["price"])
    if len(rows) <= 10:
        return rows
    gap = span / 12.0
    kept: list[dict] = []
    for item in rows:
        if not kept or item["price"] - kept[-1]["price"] >= gap or item["angle_class"] == "CARDINAL":
            if kept and item["price"] - kept[-1]["price"] < gap / 2 and item["angle_class"] != "CARDINAL":
                continue
            kept.append(item)
    return kept[:12]


def _session_open(symbol: str, day: date) -> datetime:
    """Daily-open reference used for the 0° ascendant mark."""
    group = _group_for(symbol)
    if group == "crypto":
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    if group == "fx":
        prior = day - timedelta(days=1)
        return datetime(prior.year, prior.month, prior.day, 17, 0, tzinfo=ZoneInfo("America/New_York"))
    return datetime(day.year, day.month, day.day, 9, 30, tzinfo=ZoneInfo("America/New_York"))


def _stamp_from_index(frame: pd.DataFrame, index: int) -> str | None:
    if 0 <= index < len(frame):
        return pd.Timestamp(frame.index[index]).date().isoformat()
    if index >= len(frame):
        extra = index - (len(frame) - 1)
        return (pd.Timestamp(frame.index[-1]).date() + timedelta(days=extra)).isoformat()
    return None


def _ascendant_block(symbol: str, day: date) -> dict:
    reference = _session_open(symbol, day)
    key = reference.isoformat()
    cached = _ASCENDANT_CACHE.get(key)
    if cached is not None:
        return cached
    milestones = project_ascendant_milestones(
        reference,
        float(DEMO_PROFILE["latitude"]),
        float(DEMO_PROFILE["longitude"]),
    )
    block = {
        "reference": reference.isoformat(),
        "city": DEMO_PROFILE["city"],
        "milestones": [
            {
                "degrees": item.degrees_from_reference,
                "time": item.timestamp.isoformat(),
                "ascendant": round(item.ascendant, 2),
            }
            for item in milestones
        ],
    }
    _ASCENDANT_CACHE[key] = block
    return block


def _ellipse_block(frame: pd.DataFrame, start, end) -> dict | None:
    delta_bars = abs(end.index - start.index)
    delta_price = abs(end.price - start.price)
    if delta_bars <= 0 or delta_price <= 0:
        return None
    price_unit = geometry_price_unit(start.price)
    minor_bars = (delta_price / price_unit) * DEFAULT_TIME_UNIT
    model = build_ellipse(float(delta_bars), float(minor_bars))
    projections = []
    for item in model.projections:
        projections.append(
            {
                "angle_deg": item.angle_deg,
                "arc_bars": round(item.arc_bars, 2),
                "rounded_bars": item.rounded_bars,
                "bars_15m_from_4h": round(convert_bars(item.arc_bars, 240, 15), 2),
                "date": _stamp_from_index(frame, start.index + item.rounded_bars),
            }
        )
    return {
        "start_date": start.date.isoformat(),
        "major_diameter": round(model.major_diameter, 2),
        "minor_diameter": round(model.minor_diameter, 2),
        "focus": round(model.focus, 2),
        "projections": projections,
    }


def _vibration_block(anchor: date, start: date, end: date, table) -> dict:
    target, hits = find_vibration_repeats(
        "Mercury",
        "Pluto",
        anchor,
        start=start,
        end=end,
        frame="heliocentric",
        table=table,
    )
    return {
        "pair": ["Mercury", "Pluto"],
        "anchor": anchor.isoformat(),
        "separation": target,
        "hits": [
            {"date": hit.date.isoformat(), "separation": hit.separation, "orb": hit.orb}
            for hit in hits
            if hit.date != anchor
        ],
    }


READING_BODIES = (
    "Sun",
    "Moon",
    "Mercury",
    "Venus",
    "Mars",
    "Jupiter",
    "Saturn",
    "Uranus",
    "Neptune",
    "Pluto",
    "MeanNode",
)


def _bar_stamp(index) -> str:
    stamp = pd.Timestamp(index)
    if stamp.hour or stamp.minute or stamp.second:
        return stamp.isoformat()
    return stamp.date().isoformat()


def _nearest_levels(last_close: float, rows: list[dict], side: str, limit: int = 5) -> list[dict]:
    if side == "up":
        chosen = [row for row in rows if row["price"] > last_close]
        chosen.sort(key=lambda row: row["price"])
    else:
        chosen = [row for row in rows if row["price"] < last_close]
        chosen.sort(key=lambda row: row["price"], reverse=True)
    unique: list[dict] = []
    seen: set[float] = set()
    for row in chosen:
        key = round(row["price"], 4)
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
        if len(unique) >= limit:
            break
    return unique


def _moon_marker(day: date) -> dict:
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - timedelta(hours=18)
    samples = []
    cursor = start
    end = start + timedelta(hours=60)
    while cursor <= end:
        samples.append((cursor, moon_distance_km(cursor)))
        cursor += timedelta(minutes=20)
    moment, distance = min(samples, key=lambda item: item[1])
    near = abs((moment.date() - day).days) <= 1 and distance <= 360000
    sample_at = moment if near else datetime(day.year, day.month, day.day, 1, 28, tzinfo=timezone.utc)
    return {
        "distance_km": round(moon_distance_km(sample_at)),
        "perigee_km": round(distance),
        "perigee_time": moment.isoformat(),
        "near_perigee": near,
        "label": "Near perigee" if near else "Moon distance",
    }


def _market_reading(symbol: str, frame: pd.DataFrame, when: date, pivots: list, last_close: float, table) -> dict:
    trend = snapshot_trend(frame) if len(frame) >= 30 else None
    rows: list[dict] = []
    for pivot in pivots[-2:]:
        for level in project_price_levels(float(pivot.price), turns=3, scale=scale_factor(float(pivot.price))):
            rows.append(
                {
                    "price": round(level.price, 4),
                    "label": f"Square of Nine {level.angle_deg:.0f}° {level.angle_class.value.lower()} from {pivot.date.isoformat()}",
                    "source": "square_of_nine",
                }
            )
    selected = select_fan_anchor(pivots, last_close)
    if selected is not None:
        anchor, other, direction = selected
        other_index = int(other.index) if other is not None else len(frame) - 1
        unit = compute_unit_scale(frame, mode="swing_velocity", anchor_index=int(anchor.index), other_index=other_index)
        for ray in project_rays(int(anchor.index), float(anchor.price), direction, unit):
            rows.append(
                {
                    "price": round(ray_price(ray, len(frame) - 1), 4),
                    "label": f"Gann Fan {ray.name} from {anchor.date.isoformat()}",
                    "source": "gann_fan",
                }
            )
    try:
        snap = snapshot(pd.Timestamp(frame.index[-1]).date())
        longitudes = {body: snap["geocentric"][body] for body in READING_BODIES if body in snap["geocentric"]}
        if "MeanNode" in snap["geocentric"]:
            longitudes["MeanNode"] = snap["geocentric"]["MeanNode"]
        for line in planetary_price_lines(longitudes, last_close, bracket_pct=8.0):
            name = "Mean Node" if line.body == "MeanNode" else line.body
            rows.append(
                {
                    "price": round(line.price, 4),
                    "label": f"{name} price line",
                    "source": "planetary_price_line",
                }
            )
    except Exception:
        pass
    try:
        for pivot in calendar_pivots(frame, as_of=pd.Timestamp(frame.index[-1]).date()):
            if pivot.period == "daily":
                rows.append({"price": round(pivot.r1, 4), "label": "Daily pivot R1", "source": "pivot"})
                rows.append({"price": round(pivot.s1, 4), "label": "Daily pivot S1", "source": "pivot"})
            elif pivot.period == "weekly":
                rows.append({"price": round(pivot.r1, 4), "label": "Weekly pivot R1", "source": "pivot"})
                rows.append({"price": round(pivot.s1, 4), "label": "Weekly pivot S1", "source": "pivot"})
    except Exception:
        pass

    last_day = pd.Timestamp(frame.index[-1]).date()
    score = {"date": last_day.isoformat(), "score": 0, "confirmation": "NOT_APPLICABLE", "reasons": [], "forward": False}
    windows: list[dict] = []
    try:
        horizon = last_day + timedelta(days=30)
        aspects = detect_aspects(last_day - timedelta(days=5), horizon, table=table) if table is not None else []
        cycles = detect_cycle_events(table=table) if table is not None else []
        scored = score_range(symbol, frame, pivots, last_day, horizon, aspects, cycles, table)
        current = scored[0]
        score = {
            "date": current.date.isoformat(),
            "score": current.score,
            "confirmation": current.confirmation.value,
            "reasons": current.reasons,
            "forward": current.forward,
        }
        windows = [
            {"date": item.date.isoformat(), "score": item.score, "reasons": item.reasons}
            for item in scored[1:]
            if item.score >= 60
        ]
    except Exception:
        windows = []

    try:
        moon = _moon_marker(when)
    except Exception:
        moon = None

    regime = None if trend is None else trend.regime.replace("_", " ")
    trend_text = "Trend reading needs more bars."
    if trend is not None:
        side = "above" if trend.above_sma200 else "at or below"
        trend_text = (
            f"{regime.capitalize()}, {trend.slopes_down} of 6 moving averages sloping down, "
            f"{trend.slopes_up} sloping up, {side} the 200-day average."
        )
    swing = None
    if pivots:
        latest = pivots[-1]
        swing = {"kind": latest.kind.value, "price": round(float(latest.price), 4), "date": latest.date.isoformat()}
    return {
        "trend": None
        if trend is None
        else {
            "regime": trend.regime,
            "slopes_up": trend.slopes_up,
            "slopes_down": trend.slopes_down,
            "above_sma200": trend.above_sma200,
            "text": trend_text,
        },
        "trend_text": trend_text,
        "swing": swing,
        "upside": _nearest_levels(last_close, rows, "up"),
        "downside": _nearest_levels(last_close, rows, "down"),
        "score": score,
        "windows": windows,
        "moon": moon,
        "note": WATCH,
    }


def _group_for(symbol: str) -> str:
    upper = symbol.upper()
    for group, symbols in MARKET_GROUPS.items():
        if upper in symbols:
            return group
    return "indices"


def chart_from_frame(symbol: str, frame: pd.DataFrame, when: date) -> dict:
    if frame is None or frame.empty:
        raise ValueError(f"No bars for {symbol}")
    frame = frame[frame.index.date <= when] if hasattr(frame.index, "date") else frame
    if frame.empty:
        raise ValueError(f"No bars for {symbol} on or before {when.isoformat()}")

    intraday = len({pd.Timestamp(index).date() for index in frame.index}) < len(frame)
    bars = [
        {
            "time": pd.Timestamp(index).isoformat() if intraday else pd.Timestamp(index).date().isoformat(),
            "open": round(float(row.Open), 6),
            "high": round(float(row.High), 6),
            "low": round(float(row.Low), 6),
            "close": round(float(row.Close), 6),
        }
        for index, row in frame.iterrows()
    ]
    pivots = detect_pivots(frame)
    last_close = float(frame["Close"].iloc[-1])
    if pivots:
        anchor = pivots[-1]
        anchor_price = float(anchor.price)
        anchor_date = anchor.date
        anchor_index = min(int(anchor.index), len(frame) - 1)
        direction = "up" if anchor.kind == PivotKind.LOW else "down"
    else:
        anchor_price = last_close
        anchor_date = pd.Timestamp(frame.index[-1]).date()
        anchor_index = len(frame) - 1
        direction = "up"

    visible_low = float(frame["Low"].min())
    visible_high = float(frame["High"].max())
    pad = max((visible_high - visible_low) * 0.08, 1e-6)
    band_low = visible_low - pad
    band_high = visible_high + pad

    square_scale = chart_square_scale(anchor_price, band_low, band_high)
    squares = _square_rows(anchor_price, band_low, band_high, square_scale)

    selected_fan = select_fan_anchor(pivots, last_close)
    if selected_fan is not None:
        fan_anchor, fan_other, fan_direction = selected_fan
        fan_index = min(int(fan_anchor.index), len(frame) - 1)
        fan_price = float(fan_anchor.price)
        fan_end = min(int(fan_other.index), len(frame) - 1) if fan_other is not None else len(frame) - 1
    else:
        fan_index = anchor_index
        fan_price = anchor_price
        fan_direction = direction
        fan_end = len(frame) - 1
    unit = compute_unit_scale(frame, mode="swing_velocity", anchor_index=fan_index, other_index=fan_end)
    fans = []
    for ray in project_rays(fan_index, fan_price, fan_direction, unit, ratios=FAN_RATIOS):
        fans.append(
            {
                "name": ray.name,
                "points": [
                    {"time": bars[index]["time"], "price": round(ray_price(ray, index), 6)}
                    for index in range(fan_index, len(frame))
                ],
            }
        )

    box = None
    geometry = None
    ellipse = None
    if len(pivots) >= 2:
        start, end = pivots[-2], pivots[-1]
        grid = project_boxes(start.date, start.price, end.date, end.price, extension_cycles=1)[0]
        box = {
            "price_levels": {key: round(value, 6) for key, value in grid.price_levels.items()},
            "time_levels": {key: value.isoformat() for key, value in grid.time_levels.items()},
        }
        delta_bars = abs(end.index - start.index)
        delta_price = abs(end.price - start.price)
        if delta_bars > 0 and delta_price > 0:
            swing = measure_swing(delta_bars, delta_price, price_unit=geometry_price_unit(start.price))
            projections = []
            for item in swing.projections:
                target = start.index + item.rounded_candles
                stamp = None
                if 0 <= target < len(frame):
                    stamp = pd.Timestamp(frame.index[target]).date().isoformat()
                elif target >= len(frame):
                    stamp = (pd.Timestamp(frame.index[-1]).date() + timedelta(days=target - (len(frame) - 1))).isoformat()
                projections.append(
                    {
                        "multiple": item.multiple,
                        "candles": round(item.candles, 2),
                        "date": stamp,
                    }
                )
            geometry = {
                "start_date": start.date.isoformat(),
                "end_date": end.date.isoformat(),
                "delta_bars": delta_bars,
                "delta_price": round(delta_price, 6),
                "projections": projections,
            }
            ellipse = _ellipse_block(frame, start, end)

    start_day = pd.Timestamp(frame.index[0]).date()
    end_day = pd.Timestamp(frame.index[-1]).date()
    cycles = []
    table = None
    vibration = {"pair": ["Mercury", "Pluto"], "anchor": anchor_date.isoformat(), "separation": None, "hits": []}
    try:
        table = longitude_table(min(start_day, anchor_date), max(end_day, when) + timedelta(days=45))
        vibration = _vibration_block(anchor_date, start_day, end_day + timedelta(days=45), table)
        for event in detect_cycle_events(table=table):
            label = CYCLE_LABELS.get(event.kind)
            if not label:
                continue
            day = event.timestamp.date()
            if start_day <= day <= end_day:
                cycles.append({"date": day.isoformat(), "kind": event.kind, "label": label})
    except Exception:
        cycles = []
        vibration = {"pair": ["Mercury", "Pluto"], "anchor": anchor_date.isoformat(), "separation": None, "hits": []}

    try:
        ascendant = _ascendant_block(symbol, when)
    except Exception:
        ascendant = {"reference": None, "city": DEMO_PROFILE["city"], "milestones": []}

    gann_cycles = [
        {
            "date": item.target_date.isoformat(),
            "source": item.source,
            "bars_or_days": item.bars_or_days,
        }
        for item in cycle_dates_in_range(project_time_cycles(anchor_date, max_days=400), start_day, end_day + timedelta(days=45))
        if item.calendar == "calendar"
    ][:24]

    degree_levels = []
    planet_lines = []
    try:
        modulus = chart_degree_modulus(last_close, visible_high - visible_low)
        raw_degrees = planetary_degree_levels(
            end_day,
            last_close,
            bodies=("Sun", "Moon", "Mars", "Jupiter", "Saturn"),
            modulus=modulus,
        )
        nearest_degree: dict[str, dict] = {}
        for item in raw_degrees:
            if not band_low <= item.price <= band_high:
                continue
            current = nearest_degree.get(item.body)
            candidate = {"body": item.body, "price": item.price, "longitude": item.longitude, "modulus": modulus}
            if current is None or abs(item.price - last_close) < abs(current["price"] - last_close):
                nearest_degree[item.body] = candidate
        degree_levels = sorted(nearest_degree.values(), key=lambda item: item["price"])
        snap = snapshot(end_day)
        bracket = max(18.0, (band_high - band_low) / max(last_close, 1e-9) * 50.0)
        planet_lines = [
            {"body": line.body, "harmonic": line.harmonic, "price": round(line.price, 6)}
            for line in planetary_price_lines(
                {key: value for key, value in snap["geocentric"].items() if key in {"Sun", "Jupiter", "Saturn", "Mars"}},
                last_close,
                bracket_pct=bracket,
            )
            if band_low <= line.price <= band_high
        ][:6]
    except Exception:
        degree_levels = []
        planet_lines = []

    return {
        "symbol": symbol,
        "group": _group_for(symbol),
        "date": when.isoformat(),
        "last_close": round(last_close, 6),
        "anchor_price": round(anchor_price, 6),
        "anchor_date": anchor_date.isoformat(),
        "square_scale": square_scale,
        "fan_anchor_date": bars[fan_index]["time"],
        "fan_anchor_price": round(fan_price, 6),
        "fan_direction": fan_direction,
        "bars": bars,
        "square_of_nine": squares,
        "fans": fans,
        "box": box,
        "geometry": geometry,
        "ellipse": ellipse,
        "vibration": vibration,
        "ascendant": ascendant,
        "astro_cycles": cycles,
        "gann_cycles": gann_cycles,
        "degree_price": degree_levels,
        "planetary_lines": planet_lines,
        "reading": _market_reading(symbol, frame, when, pivots, last_close, table),
        "note": WATCH,
    }


def chart_payload(
    symbol: str,
    when: date | None = None,
    lookback_days: int = 220,
    interval: str = "1d",
) -> dict:
    when = when or date.today()
    interval = "15m" if interval in {"15m", "15M"} else "1d"
    history_days = 5 if interval == "15m" else max(lookback_days, 560)
    frame = load_ohlcv(symbol, start=when - timedelta(days=history_days), end=when, interval=interval)
    payload = chart_from_frame(symbol, frame, when)
    payload["interval"] = interval
    if interval == "1d" and len(payload["bars"]) > lookback_days:
        payload["bars"] = payload["bars"][-lookback_days:]
    return payload
