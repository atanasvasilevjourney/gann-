"""Planetary aspect detection, orb windows, and harmonic scores."""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import combinations

import pandas as pd

from gann_astro_engine.astro.ephemeris import (
    OUTER_BODIES,
    angular_separation,
    longitude_table,
)
from gann_astro_engine.core.types import AspectEvent

ASPECTS = {
    "conjunction": 0.0,
    "semi-square": 45.0,
    "sextile": 60.0,
    "square": 90.0,
    "trine": 120.0,
    "sesquiquadrate": 135.0,
    "opposition": 180.0,
}

ASPECT_WEIGHTS = {
    "conjunction": 1.0,
    "opposition": 0.95,
    "square": 0.9,
    "trine": 0.7,
    "sextile": 0.55,
    "semi-square": 0.5,
    "sesquiquadrate": 0.5,
}


def orb_for_pair(body_a: str, body_b: str, inner_orb: float = 1.0, outer_orb: float = 0.5) -> float:
    if body_a in OUTER_BODIES or body_b in OUTER_BODIES:
        return outer_orb
    return inner_orb


def _bodies_for_frame(frame: str, columns: list[str]) -> list[str]:
    prefix = "geo_" if frame == "geocentric" else "helio_"
    names = []
    for col in columns:
        if col.startswith(prefix) and col.endswith("_lon"):
            names.append(col[len(prefix) : -4])
    return names


def detect_aspects_from_table(
    table: pd.DataFrame,
    frame: str = "geocentric",
    inner_orb: float = 1.0,
    outer_orb: float = 0.5,
) -> list[AspectEvent]:
    prefix = "geo_" if frame == "geocentric" else "helio_"
    bodies = _bodies_for_frame(frame, list(table.columns))
    events: list[AspectEvent] = []

    for ts, row in table.iterrows():
        stamp = pd.Timestamp(ts).to_pydatetime().replace(tzinfo=timezone.utc)
        for body_a, body_b in combinations(bodies, 2):
            lon_a = float(row[f"{prefix}{body_a}_lon"])
            lon_b = float(row[f"{prefix}{body_b}_lon"])
            separation = angular_separation(lon_a, lon_b)
            allowed = orb_for_pair(body_a, body_b, inner_orb, outer_orb)
            for aspect_name, angle in ASPECTS.items():
                orb = abs(separation - angle)
                if orb <= allowed:
                    events.append(
                        AspectEvent(
                            timestamp=stamp,
                            body_a=body_a,
                            body_b=body_b,
                            aspect=aspect_name,
                            angle=angle,
                            separation=round(separation, 4),
                            orb=round(orb, 4),
                            frame=frame,  # type: ignore[arg-type]
                            exact=orb <= 0.15,
                        )
                    )
    return events


def detect_aspects(
    start,
    end,
    frames: tuple[str, ...] = ("geocentric", "heliocentric"),
    inner_orb: float = 1.0,
    outer_orb: float = 0.5,
    table: pd.DataFrame | None = None,
) -> list[AspectEvent]:
    table = table if table is not None else longitude_table(start, end)
    events: list[AspectEvent] = []
    for frame in frames:
        events.extend(
            detect_aspects_from_table(table, frame=frame, inner_orb=inner_orb, outer_orb=outer_orb)
        )
    return events


def daily_aspect_scores(events: list[AspectEvent]) -> dict:
    scores: dict = {}
    for event in events:
        day = event.timestamp.date()
        weight = ASPECT_WEIGHTS.get(event.aspect, 0.4)
        if event.body_a in OUTER_BODIES or event.body_b in OUTER_BODIES:
            weight *= 1.35
        tightness = max(0.0, 1.0 - event.orb)
        scores[day] = scores.get(day, 0.0) + weight * tightness
    return scores


def aspects_on_date(events: list[AspectEvent], day) -> list[AspectEvent]:
    return [event for event in events if event.timestamp.date() == day]


def refine_exact_aspects(events: list[AspectEvent], table: pd.DataFrame) -> list[AspectEvent]:
    """Mark near-exact hits already sampled on the daily grid. Daily resolution is the engine default."""
    return events
