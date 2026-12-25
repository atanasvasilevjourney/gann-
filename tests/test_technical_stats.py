"""Trend, calendar pivots, and weekday statistics."""

from datetime import date

import numpy as np
import pandas as pd

from gann_astro_engine.stats.weekday import weekday_statistics
from gann_astro_engine.technical.calendar_pivots import calendar_pivots, floor_pivots
from gann_astro_engine.technical.trend import snapshot_trend


def _daily_frame(n: int = 400) -> pd.DataFrame:
    idx = pd.bdate_range("2024-01-02", periods=n)
    close = 100 + np.linspace(0, 40, n)
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 1.0,
            "Low": close - 1.0,
            "Close": close,
            "Volume": np.full(n, 1000.0),
        },
        index=idx,
    )


def test_floor_pivot_formula():
    levels = floor_pivots(110, 100, 105)
    assert levels["pivot"] == 105
    assert levels["r1"] == 110
    assert levels["s1"] == 100


def test_half_year_pivot_uses_prior_half():
    df = _daily_frame()
    levels = calendar_pivots(df, as_of=date(2025, 3, 3))
    half = next(item for item in levels if item.period == "half_year")
    assert half.source_start == date(2024, 7, 1)
    assert half.source_end == date(2024, 12, 31)
    assert half.pivot > 0


def test_uptrend_counts_rising_averages():
    snap = snapshot_trend(_daily_frame())
    assert snap.slopes_up >= 5
    assert snap.regime == "trend_up"
    assert snap.above_sma200


def test_weekday_statistics_cover_five_days():
    rows = weekday_statistics(_daily_frame())
    assert [row.weekday for row in rows] == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    assert all(row.count > 0 for row in rows)
