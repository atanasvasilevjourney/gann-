"""Moving-average slope, MACD, and trend-count summary."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

MA_PERIODS = (10, 20, 50, 100, 200, 325)


@dataclass(frozen=True)
class TrendSnapshot:
    close: float
    slopes_up: int
    slopes_down: int
    macd: float
    macd_signal: float
    macd_hist: float
    macd_cross: str
    regime: str
    above_sma200: bool


def add_trend_columns(df: pd.DataFrame, periods: tuple[int, ...] = MA_PERIODS) -> pd.DataFrame:
    out = df.copy()
    for period in periods:
        out[f"sma_{period}"] = out["Close"].rolling(period, min_periods=period).mean()
        out[f"sma_{period}_slope"] = out[f"sma_{period}"].diff()
    ema_fast = out["Close"].ewm(span=12, adjust=False).mean()
    ema_slow = out["Close"].ewm(span=26, adjust=False).mean()
    out["macd"] = ema_fast - ema_slow
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]
    return out


def snapshot_trend(df: pd.DataFrame, periods: tuple[int, ...] = MA_PERIODS) -> TrendSnapshot:
    framed = add_trend_columns(df, periods)
    row = framed.iloc[-1]
    prev = framed.iloc[-2] if len(framed) > 1 else row
    slopes_up = 0
    slopes_down = 0
    for period in periods:
        slope = row.get(f"sma_{period}_slope")
        if pd.isna(slope):
            continue
        if slope > 0:
            slopes_up += 1
        elif slope < 0:
            slopes_down += 1

    cross = "none"
    if prev["macd"] <= prev["macd_signal"] and row["macd"] > row["macd_signal"]:
        cross = "bullish"
    elif prev["macd"] >= prev["macd_signal"] and row["macd"] < row["macd_signal"]:
        cross = "bearish"

    if slopes_up >= 5:
        regime = "trend_up"
    elif slopes_down >= 5:
        regime = "trend_down"
    else:
        regime = "mixed"

    sma200 = row.get("sma_200")
    above = bool(pd.notna(sma200) and float(row["Close"]) > float(sma200))
    return TrendSnapshot(
        close=float(row["Close"]),
        slopes_up=slopes_up,
        slopes_down=slopes_down,
        macd=float(row["macd"]),
        macd_signal=float(row["macd_signal"]),
        macd_hist=float(row["macd_hist"]),
        macd_cross=cross,
        regime=regime,
        above_sma200=above,
    )
