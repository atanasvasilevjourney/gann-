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


def moon_conjunctions(start: date, end: date, orb: float = 1.0, step_hours: int = 1) -> list[TimingEvent]:
    """Scan hourly so a Moon conjunction is not missed between daily snapshots."""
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

    def _lon(key: str, t) -> float:
        apparent = earth.at(t).observe(eph[key]).apparent()
        _, lon, _ = apparent.frame_latlon(ecliptic_frame)
        return float(lon.degrees) % 360.0

    hits: dict[tuple[date, str], TimingEvent] = {}
    cursor = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
    stop = datetime(end.year, end.month, end.day, tzinfo=timezone.utc) + timedelta(days=1)
    while cursor < stop:
        t = ts.from_datetime(cursor)
        moon = _lon("moon", t)
        for name, key in bodies.items():
            sep = angular_separation(moon, _lon(key, t))
            if sep <= orb:
                pair = f"Moon-{name}"
                hits[(cursor.date(), pair)] = TimingEvent(
                    date=cursor.date(),
                    kind="conjunction",
                    detail=pair,
                    bodies=("Moon", name),
                )
        cursor += timedelta(hours=step_hours)
    return list(hits.values())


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
