"""Weekday return statistics and a rolling strength score."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")


@dataclass(frozen=True)
class WeekdayStat:
    weekday: str
    count: int
    average_return: float
    average_up: float
    average_down: float
    frequency_up: float
    frequency_down: float
    strength: float
    last_n_strength: float


def _strength(returns: pd.Series) -> float:
    if returns.empty:
        return 0.0
    up = returns[returns > 0]
    down = returns[returns < 0]
    freq_up = len(up) / len(returns)
    freq_down = len(down) / len(returns)
    avg_up = float(up.mean()) if len(up) else 0.0
    avg_down = float(down.mean()) if len(down) else 0.0
    return freq_up * avg_up + freq_down * avg_down


def weekday_statistics(df: pd.DataFrame, last_n: int = 10) -> list[WeekdayStat]:
    close = df["Close"].astype(float)
    returns = close.pct_change().dropna()
    index = pd.to_datetime(returns.index)
    rows: list[WeekdayStat] = []
    for weekday_index, name in enumerate(WEEKDAYS):
        subset = returns[index.day_of_week == weekday_index]
        up = subset[subset > 0]
        down = subset[subset < 0]
        recent = subset.iloc[-last_n:]
        rows.append(
            WeekdayStat(
                weekday=name,
                count=int(len(subset)),
                average_return=float(subset.mean()) if len(subset) else 0.0,
                average_up=float(up.mean()) if len(up) else 0.0,
                average_down=float(down.mean()) if len(down) else 0.0,
                frequency_up=float(len(up) / len(subset)) if len(subset) else 0.0,
                frequency_down=float(len(down) / len(subset)) if len(subset) else 0.0,
                strength=_strength(subset),
                last_n_strength=_strength(recent),
            )
        )
    return rows
