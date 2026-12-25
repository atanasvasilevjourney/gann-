"""Gann Box geometry and non-repainting pivots."""

from datetime import date

import numpy as np
import pandas as pd

from gann_astro_engine.core.pivots import detect_pivots, pivots_known_on
from gann_astro_engine.gann.gann_box import build_gann_box, project_boxes


def test_gann_box_eighths_and_thirds():
    box = build_gann_box(date(2026, 1, 1), 100.0, date(2026, 1, 9), 180.0)
    assert box.price_levels["1/8"] == 110.0
    assert box.price_levels["4/8"] == 140.0
    assert box.price_levels["8/8"] == 180.0
    assert abs(box.price_levels["1/3"] - (100.0 + 80.0 / 3.0)) < 1e-9
    assert box.time_levels["4/8"] == date(2026, 1, 5)
    assert box.time_levels["8/8"] == date(2026, 1, 9)


def test_gann_box_forward_extension():
    boxes = project_boxes(date(2026, 1, 1), 100.0, date(2026, 1, 11), 200.0, extension_cycles=2)
    assert len(boxes) == 3
    assert boxes[1].t1 == date(2026, 1, 11)
    assert boxes[1].p1 == 200.0
    assert boxes[2].t1 == date(2026, 1, 21)
    assert boxes[2].p1 == 300.0
    assert boxes[1].price_levels["8/8"] == 300.0


def _synthetic_trend_frame() -> pd.DataFrame:
    # Build a clean swing: rise, peak, drop, trough, rise
    prices = (
        list(np.linspace(100, 130, 20))
        + list(np.linspace(130, 90, 20))
        + list(np.linspace(90, 125, 20))
    )
    idx = pd.bdate_range("2024-01-02", periods=len(prices))
    close = np.array(prices, dtype=float)
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.8,
            "Low": close - 0.8,
            "Close": close,
            "Volume": np.full(len(close), 1_000_000),
        },
        index=idx,
    )


def test_pivot_detector_has_no_lookahead():
    df = _synthetic_trend_frame()
    pivots = detect_pivots(df, atr_period=5, min_swing_atr=1.0, left_bars=3, right_bars=3)
    assert pivots, "expected at least one confirmed swing"
    for pivot in pivots:
        assert pivot.confirmed_index == pivot.index + 3
        assert pivot.confirmed_index < len(df)
        # A bar before confirmation cannot know the pivot
        known_before = pivots_known_on(pivots, df.index[pivot.confirmed_index - 1].date())
        assert pivot not in known_before
        known_after = pivots_known_on(pivots, pivot.confirmed_date)
        assert pivot in known_after
