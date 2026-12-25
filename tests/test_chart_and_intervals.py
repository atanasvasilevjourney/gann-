"""Chart overlays and interval helpers."""

from datetime import date

import numpy as np
import pandas as pd

from gann_astro_engine.chart import build_chart
from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.core.types import CycleEvent
from gann_astro_engine.data.market_loader import normalize_interval, resample_ohlcv
from datetime import datetime, timezone


def _frame(n: int = 80) -> pd.DataFrame:
    idx = pd.bdate_range("2024-01-02", periods=n)
    close = 100 + np.linspace(0, 20, n) + np.sin(np.linspace(0, 8, n)) * 3
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 1.2,
            "Low": close - 1.2,
            "Close": close,
            "Volume": np.full(n, 1000.0),
        },
        index=idx,
    )


def test_normalize_interval_aliases():
    assert normalize_interval("daily") == "1d"
    assert normalize_interval("4H") == "4h"
    assert normalize_interval("weekly") == "1wk"


def test_resample_4h_reduces_hourly_bars():
    idx = pd.date_range("2024-01-02", periods=12, freq="h")
    close = np.arange(12, dtype=float) + 100
    hourly = pd.DataFrame(
        {"Open": close, "High": close + 0.5, "Low": close - 0.5, "Close": close, "Volume": np.ones(12)},
        index=idx,
    )
    resampled = resample_ohlcv(hourly, "4h")
    assert len(resampled) == 3
    assert resampled["High"].iloc[0] == hourly["High"].iloc[:4].max()
    assert resampled["Close"].iloc[0] == hourly["Close"].iloc[3]


def test_chart_contains_candles_and_fan():
    df = _frame()
    pivots = detect_pivots(df, atr_period=5, min_swing_atr=0.4, left_bars=2, right_bars=2)
    cycles = [
        CycleEvent(
            timestamp=datetime(2024, 2, 9, tzinfo=timezone.utc),
            kind="new_moon",
            body="Moon",
        )
    ]
    fig = build_chart("TEST", df, pivots=pivots, events=[], cycles=cycles)
    names = [trace.name for trace in fig.data]
    assert "OHLC" in names
    assert any(name and name.startswith("Fan ") for name in names)
    assert fig.layout.xaxis.rangeslider.visible is False
