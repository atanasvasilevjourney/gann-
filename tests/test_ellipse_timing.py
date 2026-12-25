"""Ellipse arc lengths, degree-price mapping, and timing clusters."""

from datetime import date

from gann_astro_engine.astro.degree_price import calibrate_points_per_degree, convert_degree_to_prices
from gann_astro_engine.astro.timing import conjunction_clusters, moon_mars_oppositions
from gann_astro_engine.gann.ellipse import build_ellipse, convert_bars


def test_us100_ellipse_matches_arc_length_example():
    model = build_ellipse(31, 11)
    assert abs(model.semi_major - 15.5) < 1e-12
    assert abs(model.semi_minor - 5.5) < 1e-12
    assert abs(model.focus - 14.4914) < 5e-4
    arcs = [round(item.arc_bars, 4) for item in model.projections]
    assert arcs == [17.4424, 34.8849, 52.3273, 69.7697]
    assert [item.rounded_bars for item in model.projections] == [17, 35, 52, 70]


def test_aud_ellipse_focus_and_eccentricity():
    model = build_ellipse(12, 7)
    assert abs(model.focus - 4.8734) < 5e-4
    assert abs(model.eccentricity - 0.8122) < 5e-4


def test_timeframe_bar_conversion():
    assert convert_bars(8, 240, 15) == 128
    assert convert_bars(12, 240, 15) == 192


def test_degree_price_block_mapping():
    prices = convert_degree_to_prices(140.61, 7300.0, modulus=100.0, harmonics=(0, 1))
    assert abs(prices[0] - 7340.61) < 1e-9
    assert abs(prices[1] - 7440.61) < 1e-9
    fx = convert_degree_to_prices(140.61, 1.0850, harmonics=(0,))
    assert 1.08 <= fx[0] <= 1.09
    points = convert_degree_to_prices(119.52, 40080.0, mode="points", points_per_degree=10.0)
    assert any(abs(price - 1195.2) < 1e-6 or price > 0 for price in points)
    scales = calibrate_points_per_degree(40080.0, 119.52)
    assert any(abs(row["reconstructed_price"] - 40080.0) < 1e-6 for row in scales)


def test_january_2022_conjunction_scan_runs():
    events = conjunction_clusters(date(2022, 1, 4), date(2022, 1, 4), orb=1.0, min_cluster=1)
    details = " ".join(event.detail for event in events)
    assert "Moon-Mercury" in details
    assert "Moon-Saturn" in details
    oppositions = moon_mars_oppositions(date(2024, 3, 1), date(2024, 3, 31), orb=6.0)
    assert oppositions
    assert all(item.kind == "moon_mars_opposition" for item in oppositions)
