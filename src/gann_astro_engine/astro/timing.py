"""Conjunction clusters and Moon-Mars opposition windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.ephemeris import angular_separation, longitude_table


@dataclass(frozen=True)
class TimingEvent:
    date: date
    kind: str
    detail: str
    bodies: tuple[str, ...]


def conjunction_clusters(
    start: date,
    end: date,
    orb: float = 1.0,
    min_cluster: int = 2,
    frame: str = "geocentric",
) -> list[TimingEvent]:
    table = longitude_table(start, end)
    aspects = detect_aspects(start, end, frames=(frame,), inner_orb=orb, outer_orb=orb, table=table)
    by_day: dict[date, list] = {}
    for aspect in aspects:
        if aspect.aspect != "conjunction" or aspect.orb > orb:
            continue
        by_day.setdefault(aspect.timestamp.date(), []).append(aspect)

    events: list[TimingEvent] = []
    for day, items in sorted(by_day.items()):
        bodies = tuple(sorted({body for item in items for body in (item.body_a, item.body_b)}))
        kind = "conjunction_cluster" if len(items) >= min_cluster else "conjunction"
        detail = ", ".join(f"{item.body_a}-{item.body_b}" for item in items)
        events.append(TimingEvent(date=day, kind=kind, detail=detail, bodies=bodies))
    return events


def moon_mars_oppositions(
    start: date,
    end: date,
    orb: float = 6.0,
) -> list[TimingEvent]:
    table = longitude_table(start, end)
    events: list[TimingEvent] = []
    prev_sep = None
    best: tuple[date, float] | None = None
    for ts, row in table.iterrows():
        sep = angular_separation(float(row["geo_Moon_lon"]), float(row["geo_Mars_lon"]))
        delta = abs(sep - 180.0)
        day = ts.date()
        if delta <= orb:
            if best is None or delta < best[1]:
                best = (day, delta)
        elif best is not None:
            events.append(
                TimingEvent(
                    date=best[0],
                    kind="moon_mars_opposition",
                    detail=f"orb {best[1]:.2f}°",
                    bodies=("Moon", "Mars"),
                )
            )
            best = None
        prev_sep = sep
    if best is not None:
        events.append(
            TimingEvent(
                date=best[0],
                kind="moon_mars_opposition",
                detail=f"orb {best[1]:.2f}°",
                bodies=("Moon", "Mars"),
            )
        )
    return events
