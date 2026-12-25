"""Ascendant longitude and angular milestone times."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import atan2, cos, degrees, radians, sin, tan

from gann_astro_engine.astro.ephemeris import load_kernel

MILESTONES = (0.0, 45.0, 90.0, 180.0, 270.0, 360.0)


@dataclass(frozen=True)
class AscendantMilestone:
    degrees_from_reference: float
    timestamp: datetime
    ascendant: float


def _obliquity_deg(t) -> float:
    # Mean obliquity is sufficient for milestone timing at this resolution.
    t_cent = (t.tt - 2451545.0) / 36525.0
    return 23.4392911 - 0.0130042 * t_cent


def ascendant_longitude(when: datetime, latitude: float, longitude: float) -> float:
    """Return the ecliptic longitude of the ascendant in degrees."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    ts, _ = load_kernel()
    t = ts.from_datetime(when.astimezone(timezone.utc))
    lst_hours = (t.gast + longitude / 15.0) % 24.0
    ramc = radians(lst_hours * 15.0)
    eps = radians(_obliquity_deg(t))
    lat = radians(latitude)
    y = cos(ramc)
    x = -(sin(ramc) * cos(eps) + tan(lat) * sin(eps))
    asc = degrees(atan2(y, x)) % 360.0
    return asc


def _forward_delta(start: float, current: float) -> float:
    return (current - start) % 360.0


def project_ascendant_milestones(
    reference: datetime,
    latitude: float,
    longitude: float,
    milestones: tuple[float, ...] = MILESTONES,
    step_minutes: int = 2,
    max_hours: float = 30.0,
) -> list[AscendantMilestone]:
    """Find when the ascendant has advanced by each milestone from the reference."""
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)
    start_asc = ascendant_longitude(reference, latitude, longitude)
    found: dict[float, AscendantMilestone] = {
        0.0: AscendantMilestone(0.0, reference, start_asc)
    }
    cursor = reference
    limit = reference + timedelta(hours=max_hours)
    previous_progress = 0.0

    while cursor <= limit and len(found) < len(milestones):
        cursor += timedelta(minutes=step_minutes)
        current = ascendant_longitude(cursor, latitude, longitude)
        progress = _forward_delta(start_asc, current)
        # Handle the 360 wrap: progress returns to ~0 after a full cycle.
        if progress < previous_progress and previous_progress > 300:
            progress = 360.0
        for mark in milestones:
            if mark == 0.0 or mark in found:
                continue
            if previous_progress < mark <= progress or (mark == 360.0 and progress >= 359.0):
                found[mark] = AscendantMilestone(mark, cursor, current)
        previous_progress = 0.0 if progress >= 359.5 else progress

    return [found[mark] for mark in milestones if mark in found]
