"""Geometric time-projection checks from the NVIDIA and silver examples."""

from gann_astro_engine.gann.geometry_time import measure_swing


def test_nvidia_geometric_projection():
    swing = measure_swing(delta_bars=38, delta_price=52.53)
    assert abs(swing.normalized_time - 1.9) < 1e-12
    assert abs(swing.normalized_price - 0.5253) < 1e-12
    assert abs(swing.distance - 1.9713) < 5e-4
    assert abs(swing.angle_deg - 15.45) < 0.02
    assert abs(swing.primary_candles - 39.43) < 0.02
    candles = [round(item.candles, 2) for item in swing.projections]
    assert candles == [39.43, 78.85, 118.28, 157.70]


def test_silver_geometric_projection():
    swing = measure_swing(delta_bars=28, delta_price=9.9552)
    assert abs(swing.normalized_time - 1.4) < 1e-12
    assert abs(swing.normalized_price - 0.099552) < 1e-12
    assert abs(swing.distance - 1.403535) < 5e-6
    assert abs(swing.angle_deg - 4.07) < 0.02
    assert abs(swing.primary_candles - 28.07) < 0.02
    candles = [round(item.candles, 2) for item in swing.projections]
    assert candles == [28.07, 56.14, 84.21, 112.28]
