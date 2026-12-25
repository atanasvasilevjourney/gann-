"""Non-repainting swing high/low detector for Gann anchors."""

from __future__ import annotations

from datetime import date

import pandas as pd

from gann_astro_engine.core.scaling import atr
from gann_astro_engine.core.types import Pivot, PivotKind


def _as_date(value) -> date:
    ts = pd.Timestamp(value)
    return ts.date()


def detect_pivots(
    df: pd.DataFrame,
    atr_period: int = 14,
    min_swing_atr: float = 3.0,
    left_bars: int = 5,
    right_bars: int = 5,
) -> list[Pivot]:
    """
    Detect confirmed swing highs and lows without look-ahead.

    A fractal at bar i is only emitted after `right_bars` subsequent bars exist.
    The confirmation timestamp is bar i + right_bars, so historical scans cannot
    use a pivot before it would have been knowable.
    """
    if df.empty:
        return []

    required = {"High", "Low", "Close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"OHLCV frame missing columns: {sorted(missing)}")

    atr_series = atr(df, period=atr_period)
    highs = df["High"].to_numpy()
    lows = df["Low"].to_numpy()
    n = len(df)
    pivots: list[Pivot] = []

    last_opposite_price: float | None = None
    last_kind: PivotKind | None = None

    for i in range(left_bars, n - right_bars):
        window_high = highs[i - left_bars : i + right_bars + 1]
        window_low = lows[i - left_bars : i + right_bars + 1]
        bar_atr = float(atr_series.iloc[i]) if pd.notna(atr_series.iloc[i]) else 0.0
        threshold = min_swing_atr * max(bar_atr, 1e-9)

        is_high = highs[i] >= window_high.max() and highs[i] > highs[i - 1]
        is_low = lows[i] <= window_low.min() and lows[i] < lows[i - 1]

        candidate: Pivot | None = None
        if is_high and not is_low:
            price = float(highs[i])
            if last_opposite_price is None or abs(price - last_opposite_price) >= threshold:
                if last_kind != PivotKind.HIGH:
                    candidate = Pivot(
                        index=i,
                        date=_as_date(df.index[i]),
                        price=price,
                        kind=PivotKind.HIGH,
                        confirmed_index=i + right_bars,
                        confirmed_date=_as_date(df.index[i + right_bars]),
                        atr=bar_atr,
                    )
        elif is_low and not is_high:
            price = float(lows[i])
            if last_opposite_price is None or abs(price - last_opposite_price) >= threshold:
                if last_kind != PivotKind.LOW:
                    candidate = Pivot(
                        index=i,
                        date=_as_date(df.index[i]),
                        price=price,
                        kind=PivotKind.LOW,
                        confirmed_index=i + right_bars,
                        confirmed_date=_as_date(df.index[i + right_bars]),
                        atr=bar_atr,
                    )

        if candidate is None:
            continue

        # Keep alternating structure: if same kind repeats, keep the more extreme.
        if pivots and pivots[-1].kind == candidate.kind:
            prev = pivots[-1]
            better = (
                candidate.price >= prev.price
                if candidate.kind == PivotKind.HIGH
                else candidate.price <= prev.price
            )
            if better:
                pivots[-1] = candidate
                last_opposite_price = candidate.price
                last_kind = candidate.kind
            continue

        pivots.append(candidate)
        last_opposite_price = candidate.price
        last_kind = candidate.kind

    return pivots


def pivots_known_on(pivots: list[Pivot], as_of: date) -> list[Pivot]:
    """Return only pivots whose confirmation date is on or before as_of."""
    return [p for p in pivots if p.confirmed_date <= as_of]
