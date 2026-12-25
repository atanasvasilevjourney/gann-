"""Square of Nine math checks."""

from datetime import date

from gann_astro_engine.gann.square_of_nine import project_price, project_price_levels, project_time_windows


def test_square_of_nine_canonical_rotations():
    # sqrt(100) = 10; +180° adds 1 -> 11^2 = 121; +360° adds 2 -> 12^2 = 144
    assert project_price(100, 180, direction="up", scale=1.0) == 121
    assert project_price(100, 360, direction="up", scale=1.0) == 144
    assert project_price(100, 90, direction="up", scale=1.0) == 10.5 ** 2


def test_price_levels_include_cardinal_and_diagonal():
    levels = project_price_levels(100, angles=[45, 90, 180], turns=1, scale=1.0)
    classes = {level.angle_class.value for level in levels}
    assert "CARDINAL" in classes
    assert "DIAGONAL" in classes
    prices = {round(level.price, 6) for level in levels if level.direction == "up"}
    assert 121.0 in prices
    assert 144.0 in {round(project_price(100, 360, scale=1.0), 6)}


def test_time_windows_include_gann_144_divisions():
    windows = project_time_windows(date(2026, 1, 1), max_days=400)
    counts = {item.bars_or_days for item in windows if item.source == "gann_144" and item.calendar == "calendar"}
    assert 90 in counts
    assert 144 in counts
    assert 180 in counts
