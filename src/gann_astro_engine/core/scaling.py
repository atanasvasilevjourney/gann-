"""Price normalization and Gann price-to-bar unit scaling."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

ScaleMode = Literal["swing_velocity", "atr_normalized", "planetary_degree"]


def scale_factor(price: float) -> float:
    """Return S = 10^k so price * S sits in [100, 10000)."""
    if price <= 0:
        raise ValueError("price must be positive")
    scaled = float(price)
    factor = 1.0
    while scaled >= 10000:
        scaled /= 10.0
        factor /= 10.0
    while scaled < 100:
        scaled *= 10.0
        factor *= 10.0
    return factor


def normalize_price(price: float, scale: float | None = None) -> float:
    """Normalize price into the Square of Nine working magnitude."""
    s = scale if scale is not None else scale_factor(price)
    return price * s


def denormalize_price(normalized: float, scale: float) -> float:
    return normalized / scale


def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["Close"].shift(1)
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - prev_close).abs()
    low_close = (df["Low"] - prev_close).abs()
    return pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    return true_range(df).rolling(period, min_periods=1).mean()


def planetary_degree_unit(planet: str = "default") -> float:
    """Fixed harmonic ratios used as points-per-bar / degree conversions."""
    mapping = {
        "default": 1.0,
        "sun": 1.0,
        "moon": 1.0,
        "jupiter": 12.0,
        "saturn": 30.0,
        "master": 144.0,
    }
    return mapping.get(planet.lower(), 1.0)


def compute_unit_scale(
    df: pd.DataFrame,
    mode: ScaleMode = "atr_normalized",
    anchor_index: int | None = None,
    other_index: int | None = None,
    planetary_unit: float = 1.0,
    atr_period: int = 20,
) -> float:
    """
    Deterministic price-per-bar unit U.

    Modes:
      swing_velocity: |dP| / dt between two pivots
      atr_normalized: rolling ATR at the anchor bar
      planetary_degree: fixed harmonic ratio
    """
    if df.empty:
        raise ValueError("dataframe is empty")

    idx = len(df) - 1 if anchor_index is None else anchor_index
    idx = int(np.clip(idx, 0, len(df) - 1))

    if mode == "atr_normalized":
        series = atr(df, period=atr_period)
        value = float(series.iloc[idx])
        return max(value, 1e-9)

    if mode == "planetary_degree":
        return max(float(planetary_unit), 1e-9)

    if mode == "swing_velocity":
        if other_index is None:
            other_index = 0 if idx != 0 else min(1, len(df) - 1)
        other_index = int(np.clip(other_index, 0, len(df) - 1))
        dt = abs(idx - other_index)
        if dt == 0:
            return max(float(atr(df, period=atr_period).iloc[idx]), 1e-9)
        dp = abs(float(df["Close"].iloc[idx]) - float(df["Close"].iloc[other_index]))
        return max(dp / dt, 1e-9)

    raise ValueError(f"Unknown scale mode: {mode}")
