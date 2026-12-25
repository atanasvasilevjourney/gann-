"""Conjunction clusters and Moon-Mars opposition windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.ephemeris import angular_separation, load_kernel, longitude_table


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
    by_day: dict[date, list[tuple[str, tuple[str, str]]]] = {}
    for aspect in aspects:
        if aspect.aspect != "conjunction" or aspect.orb > orb:
            continue
        pair = f"{aspect.body_a}-{aspect.body_b}"
        by_day.setdefault(aspect.timestamp.date(), []).append((pair, (aspect.body_a, aspect.body_b)))

    # Daily midnight samples miss fast Moon conjunctions that perfect later the same day.
    for hit in moon_conjunctions(start, end, orb=orb):
        existing = {pair for pair, _ in by_day.get(hit.date, [])}
        reverse = "-".join(reversed(hit.detail.split("-")))
        if hit.detail in existing or reverse in existing:
            continue
        by_day.setdefault(hit.date, []).append((hit.detail, (hit.bodies[0], hit.bodies[1])))

    events: list[TimingEvent] = []
    for day, items in sorted(by_day.items()):
        pairs = [pair for pair, _ in items]
        bodies = tuple(sorted({body for _, pair_bodies in items for body in pair_bodies}))
        kind = "conjunction_cluster" if len(pairs) >= min_cluster else "conjunction"
        events.append(TimingEvent(date=day, kind=kind, detail=", ".join(pairs), bodies=bodies))
    return events


def _hourly_moon_separations(start: date, end: date) -> list[tuple[datetime, dict[str, float]]]:
    """Return hourly Moon separations to the other geocentric bodies."""
    import numpy as np
    from skyfield.framelib import ecliptic_frame

    ts, eph = load_kernel()
    earth = eph["earth"]
    bodies = {
        "Sun": "sun",
        "Mercury": "mercury",
        "Venus": "venus",
        "Mars": "mars barycenter",
        "Jupiter": "jupiter barycenter",
        "Saturn": "saturn barycenter",
        "Uranus": "uranus barycenter",
        "Neptune": "neptune barycenter",
        "Pluto": "pluto barycenter",
    }
    stamps: list[datetime] = []
    cursor = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
    stop = datetime(end.year, end.month, end.day, tzinfo=timezone.utc) + timedelta(days=1)
    while cursor < stop:
        stamps.append(cursor)
        cursor += timedelta(hours=1)

    t = ts.from_datetimes(stamps)
    moon = earth.at(t).observe(eph["moon"]).apparent().frame_latlon(ecliptic_frame)[1].degrees % 360.0
    series: list[tuple[datetime, dict[str, float]]] = []
    body_lons = {}
    for name, key in bodies.items():
        body_lons[name] = earth.at(t).observe(eph[key]).apparent().frame_latlon(ecliptic_frame)[1].degrees % 360.0

    for i, stamp in enumerate(stamps):
        seps = {}
        moon_lon = float(np.asarray(moon)[i])
        for name, lons in body_lons.items():
            seps[name] = angular_separation(moon_lon, float(np.asarray(lons)[i]))
        series.append((stamp, seps))
    return series


def moon_conjunctions(start: date, end: date, orb: float = 1.0, step_hours: int = 1) -> list[TimingEvent]:
    """Scan hourly so a Moon conjunction is not missed between daily snapshots."""
    del step_hours
    hits: dict[tuple[date, str], TimingEvent] = {}
    for stamp, seps in _hourly_moon_separations(start, end):
        for name, sep in seps.items():
            if sep <= orb:
                pair = f"Moon-{name}"
                hits[(stamp.date(), pair)] = TimingEvent(
                    date=stamp.date(),
                    kind="moon_conjunction",
                    detail=pair,
                    bodies=("Moon", name),
                )
    return list(hits.values())


def moon_mars_oppositions(
    start: date,
    end: date,
    orb: float = 6.0,
) -> list[TimingEvent]:
    best_by_day: dict[date, float] = {}
    for stamp, seps in _hourly_moon_separations(start, end):
        delta = abs(seps["Mars"] - 180.0)
        if delta <= orb:
            day = stamp.date()
            if day not in best_by_day or delta < best_by_day[day]:
                best_by_day[day] = delta
    return [
        TimingEvent(
            date=day,
            kind="moon_mars_opposition",
            detail=f"orb {orb_value:.2f}°",
            bodies=("Moon", "Mars"),
        )
        for day, orb_value in sorted(best_by_day.items())
    ]
