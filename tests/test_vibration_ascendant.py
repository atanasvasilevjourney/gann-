"""Planetary vibration repeats and ascendant milestone timing."""

from datetime import date, datetime, timezone

from gann_astro_engine.astro.ascendant import ascendant_longitude, project_ascendant_milestones
from gann_astro_engine.astro.vibration import find_vibration_repeats, pair_separation


def test_vibration_repeat_finds_later_hits():
    target, hits = find_vibration_repeats(
        "Mercury",
        "Pluto",
        date(2024, 12, 4),
        end=date(2025, 3, 1),
        frame="heliocentric",
        orb=1.0,
    )
    assert 0.0 <= target <= 180.0
    assert hits
    assert all(hit.date > date(2024, 12, 4) for hit in hits)
    measured = pair_separation("Mercury", "Pluto", date(2024, 12, 4), frame="heliocentric")
    assert abs(measured - target) < 1e-3


def test_ascendant_progresses_through_milestones():
    reference = datetime(2026, 11, 30, 22, 0, tzinfo=timezone.utc)  # 5pm New York
    lat, lon = 40.7128, -74.0060
    start = ascendant_longitude(reference, lat, lon)
    assert 0.0 <= start < 360.0
    marks = project_ascendant_milestones(reference, lat, lon, step_minutes=4, max_hours=28)
    degrees = [mark.degrees_from_reference for mark in marks]
    assert degrees[0] == 0.0
    assert 90.0 in degrees
    assert 180.0 in degrees
    times = [mark.timestamp for mark in marks]
    assert times == sorted(times)
