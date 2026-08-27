"""Tests for swing detection."""

import pandas as pd
import pytest

from gann.swings import detect_swings


def _make_df(prices: list[float]) -> pd.DataFrame:
    dates = pd.date_range("2026-01-01", periods=len(prices), freq="D")
    return pd.DataFrame(
        {
            "Open": prices,
            "High": [p * 1.01 for p in prices],
            "Low": [p * 0.99 for p in prices],
            "Close": prices,
        },
        index=dates,
    )


def test_detects_swing_high():
    prices = [100] * 5 + [110, 120, 130, 120, 110] + [100] * 5
    df = _make_df(prices)
    swings = detect_swings(df, lookback=2)
    highs = [s for s in swings if s.kind == "high"]
    assert len(highs) >= 1
    assert highs[0].price == pytest.approx(130 * 1.01)


def test_detects_swing_low():
    prices = [100] * 5 + [90, 80, 70, 80, 90] + [100] * 5
    df = _make_df(prices)
    swings = detect_swings(df, lookback=2)
    lows = [s for s in swings if s.kind == "low"]
    assert len(lows) >= 1
