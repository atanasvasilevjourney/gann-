"""Multi-layer time-price-astro confluence scoring."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from gann_astro_engine.astro.cycles import cycle_events_on_date
from gann_astro_engine.astro.price_lines import nearest_line_distance, planetary_price_lines
from gann_astro_engine.confluence.regime_filter import confirm_bar
from gann_astro_engine.core.pivots import pivots_known_on
from gann_astro_engine.core.scaling import atr, compute_unit_scale
from gann_astro_engine.core.types import (
    AspectEvent,
    ConfirmationStatus,
    ConfluenceEvent,
    CycleEvent,
    Pivot,
    PivotKind,
    TimeTarget,
)
from gann_astro_engine.gann.gann_box import project_boxes, time_division_dates
from gann_astro_engine.gann.gann_fan import nearest_ray_distance, project_rays
from gann_astro_engine.gann.square_of_nine import nearest_level_distance_pct, project_price_levels, project_time_windows
from gann_astro_engine.gann.time_cycles import project_time_cycles


def _date_set(targets: list[TimeTarget]) -> set[date]:
    return {t.target_date for t in targets}


def build_time_targets(pivots: list[Pivot], forecast_end: date) -> dict[date, list[str]]:
    hits: dict[date, list[str]] = {}
    for pivot in pivots:
        max_days = max((forecast_end - pivot.date).days, 1)
        windows = project_time_windows(pivot.date, max_days=max_days) + project_time_cycles(pivot.date, max_days=max_days)
        for item in windows:
            hits.setdefault(item.target_date, []).append(f"{item.source}:{item.bars_or_days}d from {pivot.date}")
    return hits


def score_day(
    *,
    symbol: str,
    day: date,
    df: pd.DataFrame | None,
    pivots: list[Pivot],
    time_hits: dict[date, list[str]],
    box_time_dates: set[date],
    aspects: list[AspectEvent],
    cycle_events: list[CycleEvent],
    longitudes: dict[str, float] | None,
    threshold_touch_pct: float = 0.35,
    fan_touch_atr: float = 0.35,
) -> ConfluenceEvent:
    reasons: list[str] = []
    score = 0
    time_hit = False
    astro_hit = False
    square_hit = False
    fan_or_planet_hit = False
    multi_pivot = False

    nearby_time = list(time_hits.get(day, []))
    box_near = day in box_time_dates
    if nearby_time or box_near:
        time_hit = True
        score += 25
        reasons.append("Gann time cycle or box division")

    day_aspects = [a for a in aspects if a.timestamp.date() == day]
    day_cycles = cycle_events_on_date(cycle_events, day)
    outer_bodies = {"Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"}
    # Slow outer-outer aspects can sit inside orb for months; score the exact window.
    exact_aspects = [a for a in day_aspects if a.orb <= 0.20]
    outer_aspects = [a for a in exact_aspects if a.body_a in outer_bodies or a.body_b in outer_bodies]
    major_cycles = [
        c
        for c in day_cycles
        if c.kind.startswith("station")
        or "eclipse" in c.kind
        or c.kind in {"moon_conjunction", "moon_mars_opposition"}
        or (c.kind == "ingress" and c.body in outer_bodies)
    ]
    if outer_aspects or major_cycles or len(exact_aspects) >= 2:
        astro_hit = True
        score += 25
        reasons.append("outer-planet aspect cluster" if outer_aspects else "planetary aspect/station/ingress/lunation")

    close = None
    confirmation = ConfirmationStatus.NOT_APPLICABLE
    bar_index = None
    known = pivots_known_on(pivots, day)

    if df is not None and not df.empty:
        index_dates = pd.Index(pd.to_datetime(df.index).date)
        matches = [i for i, d in enumerate(index_dates) if d == day]
        if matches:
            bar_index = matches[0]
            close = float(df["Close"].iloc[bar_index])
            high = float(df["High"].iloc[bar_index])
            low = float(df["Low"].iloc[bar_index])

            if known:
                latest = known[-1]
                levels = project_price_levels(latest.price, turns=2)
                nearest, pct = nearest_level_distance_pct(close, levels)
                touched = nearest is not None and (low <= nearest.price <= high or pct <= threshold_touch_pct)
                if touched and nearest is not None and nearest.angle_class.value in {"CARDINAL", "DIAGONAL"}:
                    square_hit = True
                    score += 20
                    reasons.append(f"Square of Nine {nearest.angle_class.value.lower()} {nearest.price:.2f}")

                unit = compute_unit_scale(df.iloc[: bar_index + 1], mode="atr_normalized", anchor_index=min(latest.index, bar_index))
                direction = "up" if latest.kind == PivotKind.LOW else "down"
                rays = project_rays(latest.index, latest.price, direction, unit)
                ray, dist = nearest_ray_distance(rays, bar_index, close)
                bar_atr = float(atr(df.iloc[: bar_index + 1]).iloc[-1])
                fan_touch = ray is not None and dist <= fan_touch_atr * max(bar_atr, 1e-9)

                planet_touch = False
                if longitudes:
                    lines = planetary_price_lines(longitudes, close)
                    line, pdist = nearest_line_distance(close, lines)
                    planet_touch = line is not None and (pdist / close * 100.0) <= threshold_touch_pct

                if fan_touch or planet_touch:
                    fan_or_planet_hit = True
                    score += 20
                    reasons.append("Gann fan ray or planetary price line")

                status, confirm_reasons = confirm_bar(
                    df,
                    bar_index,
                    one_by_one=next((r for r in rays if r.name == "1x1"), None),
                )
                confirmation = status
                reasons.extend(confirm_reasons)

    # Multi-pivot convergence: 2+ anchors project a time hit on this date
    unique_anchors = {reason.split(" from ")[-1] for reason in nearby_time if " from " in reason}
    if len(unique_anchors) >= 2:
        multi_pivot = True
        score += 10
        reasons.append("multi-pivot time convergence")

    return ConfluenceEvent(
        date=day,
        symbol=symbol,
        score=min(score, 100),
        time_hit=time_hit,
        astro_hit=astro_hit,
        square_hit=square_hit,
        fan_or_planet_hit=fan_or_planet_hit,
        multi_pivot=multi_pivot,
        confirmation=confirmation,
        reasons=reasons,
        close=close,
        forward=df is None or bar_index is None,
    )


def score_range(
    symbol: str,
    df: pd.DataFrame,
    pivots: list[Pivot],
    start: date,
    end: date,
    aspects: list[AspectEvent],
    cycle_events: list[CycleEvent],
    longitude_table: pd.DataFrame | None = None,
) -> list[ConfluenceEvent]:
    # Score time windows from the latest major anchors so every historical
    # swing does not paint a cycle on nearly every calendar day.
    anchor_pivots = pivots[-4:] if len(pivots) > 4 else pivots
    time_hits = build_time_targets(anchor_pivots, end)
    box_dates: set[date] = set()
    if len(pivots) >= 2:
        a, b = pivots[-2], pivots[-1]
        for box in project_boxes(a.date, a.price, b.date, b.price, extension_cycles=2):
            box_dates.update(time_division_dates(box))

    events: list[ConfluenceEvent] = []
    cursor = start
    lon_index = None
    if longitude_table is not None:
        lon_index = longitude_table.copy()
        lon_index.index = pd.to_datetime(lon_index.index)

    while cursor <= end:
        longitudes = None
        if lon_index is not None:
            stamp = pd.Timestamp(cursor)
            if stamp in lon_index.index:
                row = lon_index.loc[stamp]
                longitudes = {
                    col[4:-4]: float(row[col])
                    for col in lon_index.columns
                    if col.startswith("geo_") and col.endswith("_lon")
                }
        events.append(
            score_day(
                symbol=symbol,
                day=cursor,
                df=df,
                pivots=pivots,
                time_hits=time_hits,
                box_time_dates=box_dates,
                aspects=aspects,
                cycle_events=cycle_events,
                longitudes=longitudes,
            )
        )
        cursor += timedelta(days=1)
    return events
