"""Price-action confirmation for time/astro windows."""

from __future__ import annotations

import pandas as pd

from gann_astro_engine.core.scaling import atr, true_range
from gann_astro_engine.core.types import ConfirmationStatus, FanRay
from gann_astro_engine.gann.gann_fan import ray_price


def _engulfing(df: pd.DataFrame, i: int) -> bool:
    if i < 1:
        return False
    prev_open = float(df["Open"].iloc[i - 1])
    prev_close = float(df["Close"].iloc[i - 1])
    open_ = float(df["Open"].iloc[i])
    close = float(df["Close"].iloc[i])
    bullish = prev_close < prev_open and close > open_ and close >= prev_open and open_ <= prev_close
    bearish = prev_close > prev_open and close < open_ and close <= prev_open and open_ >= prev_close
    return bullish or bearish


def confirm_bar(
    df: pd.DataFrame,
    index: int,
    one_by_one: FanRay | None = None,
    atr_period: int = 14,
    expansion_mult: float = 1.5,
) -> tuple[ConfirmationStatus, list[str]]:
    """Require objective price confirmation before treating a window as actionable."""
    reasons: list[str] = []
    if index < 0 or index >= len(df):
        return ConfirmationStatus.NOT_APPLICABLE, ["no price bar"]

    atr_series = atr(df, period=atr_period)
    ranges = true_range(df)
    bar_atr = float(atr_series.iloc[index]) if pd.notna(atr_series.iloc[index]) else 0.0
    bar_range = float(ranges.iloc[index]) if pd.notna(ranges.iloc[index]) else 0.0
    close = float(df["Close"].iloc[index])
    prev_close = float(df["Close"].iloc[index - 1]) if index > 0 else close

    if one_by_one is not None and index > 0:
        ray_now = ray_price(one_by_one, index)
        ray_prev = ray_price(one_by_one, index - 1)
        crossed_up = prev_close <= ray_prev and close > ray_now
        crossed_down = prev_close >= ray_prev and close < ray_now
        if crossed_up or crossed_down:
            reasons.append("daily close crossed 1x1 Gann angle")

    if _engulfing(df, index):
        reasons.append("reversal engulfing candle")

    if bar_atr > 0 and bar_range >= expansion_mult * bar_atr:
        reasons.append(f"range expansion >= {expansion_mult:.1f}x ATR")

    if "Volume" in df.columns and index >= 20:
        vol = float(df["Volume"].iloc[index])
        avg = float(df["Volume"].iloc[index - 20 : index].mean())
        if avg > 0 and vol >= 1.5 * avg:
            reasons.append("volume expansion >= 1.5x 20-bar average")

    status = ConfirmationStatus.CONFIRMED if reasons else ConfirmationStatus.UNCONFIRMED
    return status, reasons
