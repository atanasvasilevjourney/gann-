"""Floor-trader pivots for day through year, including half-year."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class PivotLevels:
    period: str
    source_start: date
    source_end: date
    pivot: float
    r1: float
    r2: float
    r3: float
    s1: float
    s2: float
    s3: float


def floor_pivots(high: float, low: float, close: float) -> dict[str, float]:
    pivot = (high + low + close) / 3.0
    return {
        "pivot": pivot,
        "r1": 2 * pivot - low,
        "s1": 2 * pivot - high,
        "r2": pivot + (high - low),
        "s2": pivot - (high - low),
        "r3": high + 2 * (pivot - low),
        "s3": low - 2 * (high - pivot),
    }


def _period_bounds(as_of: date, period: str) -> tuple[date, date]:
    year = as_of.year
    if period == "daily":
        # Caller supplies the previous bar; bounds are filled later.
        return as_of, as_of
    if period == "weekly":
        # Previous ISO week: Monday-Sunday window ending before this week's Monday.
        weekday = as_of.weekday()
        this_monday = as_of.fromordinal(as_of.toordinal() - weekday)
        end = this_monday.fromordinal(this_monday.toordinal() - 1)
        start = end.fromordinal(end.toordinal() - 6)
        return start, end
    if period == "monthly":
        first = date(year, as_of.month, 1)
        end = first.fromordinal(first.toordinal() - 1)
        start = date(end.year, end.month, 1)
        return start, end
    if period == "quarterly":
        quarter = (as_of.month - 1) // 3
        if quarter == 0:
            return date(year - 1, 10, 1), date(year - 1, 12, 31)
        start_month = (quarter - 1) * 3 + 1
        end_month = start_month + 2
        end_day = 31 if end_month in {3, 12} else 30
        return date(year, start_month, 1), date(year, end_month, end_day)
    if period == "half_year":
        if as_of.month <= 6:
            return date(year - 1, 7, 1), date(year - 1, 12, 31)
        return date(year, 1, 1), date(year, 6, 30)
    if period == "yearly":
        return date(year - 1, 1, 1), date(year - 1, 12, 31)
    raise ValueError(f"Unknown pivot period: {period}")


def _ohlc_in_range(df: pd.DataFrame, start: date, end: date) -> tuple[float, float, float] | None:
    dates = pd.to_datetime(df.index).date
    mask = [(start <= day <= end) for day in dates]
    window = df.loc[mask]
    if window.empty:
        return None
    return float(window["High"].max()), float(window["Low"].min()), float(window["Close"].iloc[-1])


def calendar_pivots(df: pd.DataFrame, as_of: date | None = None) -> list[PivotLevels]:
    if df.empty:
        return []
    as_of = as_of or pd.Timestamp(df.index[-1]).date()
    levels: list[PivotLevels] = []

    # Daily pivot uses the previous completed bar.
    prior = df.loc[pd.to_datetime(df.index).date < as_of]
    if not prior.empty:
        high = float(prior["High"].iloc[-1])
        low = float(prior["Low"].iloc[-1])
        close = float(prior["Close"].iloc[-1])
        day = pd.Timestamp(prior.index[-1]).date()
        values = floor_pivots(high, low, close)
        levels.append(PivotLevels("daily", day, day, **values))

    for period in ("weekly", "monthly", "quarterly", "half_year", "yearly"):
        start, end = _period_bounds(as_of, period)
        ohlc = _ohlc_in_range(df, start, end)
        if ohlc is None:
            continue
        values = floor_pivots(*ohlc)
        levels.append(PivotLevels(period, start, end, **values))
    return levels
