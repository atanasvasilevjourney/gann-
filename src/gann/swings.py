"""Swing high/low detection for turning point analysis."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class SwingPoint:
    date: date
    price: float
    kind: str  # "high" or "low"
    index: int


def detect_swings(
    df: pd.DataFrame,
    lookback: int = 5,
    min_move_pct: float = 0.0,
) -> list[SwingPoint]:
    """
    Detect swing highs and lows using a symmetric lookback window.

    A swing high is a bar whose High exceeds all neighbors within lookback.
    A swing low is a bar whose Low is below all neighbors within lookback.
    """
    highs = df["High"].values
    lows = df["Low"].values
    dates = [idx.date() for idx in df.index]
    swings: list[SwingPoint] = []

    for i in range(lookback, len(df) - lookback):
        window_high = highs[i - lookback : i + lookback + 1]
        window_low = lows[i - lookback : i + lookback + 1]

        if highs[i] == window_high.max() and highs[i] > window_high[0]:
            if min_move_pct > 0:
                local_min = window_low.min()
                move = (highs[i] - local_min) / local_min * 100
                if move < min_move_pct:
                    continue
            swings.append(SwingPoint(date=dates[i], price=float(highs[i]), kind="high", index=i))

        if lows[i] == window_low.min() and lows[i] < window_low[0]:
            if min_move_pct > 0:
                local_max = window_high.max()
                move = (local_max - lows[i]) / lows[i] * 100
                if move < min_move_pct:
                    continue
            swings.append(SwingPoint(date=dates[i], price=float(lows[i]), kind="low", index=i))

    return swings


def get_swing_highs(df: pd.DataFrame, lookback: int = 5) -> list[SwingPoint]:
    return [s for s in detect_swings(df, lookback) if s.kind == "high"]


def get_swing_lows(df: pd.DataFrame, lookback: int = 5) -> list[SwingPoint]:
    return [s for s in detect_swings(df, lookback) if s.kind == "low"]
