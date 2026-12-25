"""Skyfield solar longitude benchmarks and aspect helpers."""

from datetime import date

from gann_astro_engine.astro.aspects import orb_for_pair
from gann_astro_engine.astro.ephemeris import angular_separation, longitude_table, sun_longitude_on


def _min_distance_to(target: float, values: list[float]) -> float:
    return min(angular_separation(value, target) for value in values)


def test_sun_longitude_near_equinoxes_and_solstices():
    # Hourly samples around the 2024 cardinal points (Sun moves ~0.041°/hour).
    samples = {
        0.0: date(2024, 3, 20),
        90.0: date(2024, 6, 20),
        180.0: date(2024, 9, 22),
        270.0: date(2024, 12, 21),
    }
    for target, day in samples.items():
        lons = [sun_longitude_on(day, hour_utc=hour) for hour in range(24)]
        assert _min_distance_to(target, lons) < 0.05


def test_longitude_table_contains_outer_planets():
    table = longitude_table(date(2024, 4, 8), date(2024, 4, 8))
    assert "geo_Sun_lon" in table.columns
    assert "geo_Pluto_lon" in table.columns
    assert "helio_Jupiter_lon" in table.columns
    assert "geo_TrueNode_lon" in table.columns
    sun = float(table.iloc[0]["geo_Sun_lon"])
    assert 0.0 <= sun < 360.0


def test_outer_planet_orb_is_tighter():
    assert orb_for_pair("Mars", "Venus") == 1.0
    assert orb_for_pair("Jupiter", "Saturn") == 0.5
    assert orb_for_pair("Mars", "Saturn") == 0.5
