"""Forward volatility and reversal event study with non-parametric tests."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from gann_astro_engine.core.types import ConfluenceEvent, Pivot


@dataclass
class HorizonResult:
    horizon: int
    event_mean_vol: float
    baseline_mean_vol: float
    event_reversal_rate: float
    baseline_reversal_rate: float
    mannwhitney_p: float
    bootstrap_p: float
    effect_size: float
    n_events: int
    n_baseline: int


@dataclass
class EventStudyReport:
    symbol: str
    threshold: int
    horizons: list[HorizonResult]


def _forward_abs_log_return(close: pd.Series, index: int, horizon: int) -> float | None:
    if index + horizon >= len(close):
        return None
    c0 = float(close.iloc[index])
    c1 = float(close.iloc[index + horizon])
    if c0 <= 0 or c1 <= 0:
        return None
    return abs(np.log(c1 / c0))


def _reversal_flags(df: pd.DataFrame, pivots: list[Pivot], horizon: int) -> np.ndarray:
    flags = np.zeros(len(df), dtype=bool)
    dates = [pd.Timestamp(idx).date() for idx in df.index]
    pivot_dates = {p.date for p in pivots}
    for i, day in enumerate(dates):
        window = dates[i : min(len(dates), i + horizon + 1)]
        flags[i] = any(d in pivot_dates for d in window)
    return flags


def _bootstrap_pvalue(event: np.ndarray, baseline: np.ndarray, samples: int, seed: int) -> float:
    rng = np.random.default_rng(seed)
    observed = abs(event.mean() - baseline.mean())
    pooled = np.concatenate([event, baseline])
    n_event = len(event)
    count = 0
    for _ in range(samples):
        rng.shuffle(pooled)
        diff = abs(pooled[:n_event].mean() - pooled[n_event:].mean())
        if diff >= observed:
            count += 1
    return (count + 1) / (samples + 1)


def run_event_study(
    symbol: str,
    df: pd.DataFrame,
    events: list[ConfluenceEvent],
    pivots: list[Pivot],
    threshold: int = 65,
    horizons: tuple[int, ...] = (3, 5, 10),
    bootstrap_samples: int = 1000,
    seed: int = 42,
) -> EventStudyReport:
    """
    Compare high-confluence dates against a random baseline.

    Uses only information available on each event date. Forward returns start
    at t and look ahead solely for outcome measurement, never for signal creation.
    """
    close = df["Close"]
    date_to_index = {pd.Timestamp(idx).date(): i for i, idx in enumerate(df.index)}
    event_days = {e.date for e in events if e.score >= threshold and e.date in date_to_index}

    results: list[HorizonResult] = []
    rng = np.random.default_rng(seed)

    for horizon in horizons:
        event_vol = []
        for day in sorted(event_days):
            value = _forward_abs_log_return(close, date_to_index[day], horizon)
            if value is not None:
                event_vol.append(value)
        event_arr = np.array(event_vol, dtype=float)

        eligible = [
            i
            for i, idx in enumerate(df.index)
            if pd.Timestamp(idx).date() not in event_days and i + horizon < len(df)
        ]
        sample_n = min(len(eligible), max(len(event_arr) * 3, len(event_arr)))
        if sample_n == 0 or len(event_arr) == 0:
            results.append(
                HorizonResult(
                    horizon=horizon,
                    event_mean_vol=float("nan"),
                    baseline_mean_vol=float("nan"),
                    event_reversal_rate=float("nan"),
                    baseline_reversal_rate=float("nan"),
                    mannwhitney_p=float("nan"),
                    bootstrap_p=float("nan"),
                    effect_size=float("nan"),
                    n_events=len(event_arr),
                    n_baseline=0,
                )
            )
            continue

        chosen = rng.choice(eligible, size=sample_n, replace=False)
        baseline_arr = np.array(
            [_forward_abs_log_return(close, int(i), horizon) for i in chosen],
            dtype=float,
        )

        mw = stats.mannwhitneyu(event_arr, baseline_arr, alternative="two-sided")
        pooled_std = np.sqrt(((event_arr.std(ddof=1) ** 2) + (baseline_arr.std(ddof=1) ** 2)) / 2.0)
        effect = float((event_arr.mean() - baseline_arr.mean()) / pooled_std) if pooled_std > 0 else 0.0

        reversals = _reversal_flags(df, pivots, horizon)
        event_rev = np.array([reversals[date_to_index[d]] for d in event_days if date_to_index[d] + horizon < len(df)])
        base_rev = reversals[chosen]

        results.append(
            HorizonResult(
                horizon=horizon,
                event_mean_vol=float(event_arr.mean()),
                baseline_mean_vol=float(baseline_arr.mean()),
                event_reversal_rate=float(event_rev.mean()) if len(event_rev) else float("nan"),
                baseline_reversal_rate=float(base_rev.mean()) if len(base_rev) else float("nan"),
                mannwhitney_p=float(mw.pvalue),
                bootstrap_p=float(_bootstrap_pvalue(event_arr, baseline_arr, bootstrap_samples, seed + horizon)),
                effect_size=effect,
                n_events=int(len(event_arr)),
                n_baseline=int(len(baseline_arr)),
            )
        )

    return EventStudyReport(symbol=symbol, threshold=threshold, horizons=results)


def run_event_study_on_dates(
    symbol: str,
    df: pd.DataFrame,
    event_dates: list,
    pivots: list[Pivot],
    horizons: tuple[int, ...] = (3, 5, 10),
    bootstrap_samples: int = 1000,
    seed: int = 42,
) -> EventStudyReport:
    """Run the same forward-volatility study on an explicit list of timing dates."""
    events = [
        ConfluenceEvent(date=day, symbol=symbol, score=100)
        for day in event_dates
    ]
    return run_event_study(
        symbol,
        df,
        events,
        pivots,
        threshold=100,
        horizons=horizons,
        bootstrap_samples=bootstrap_samples,
        seed=seed,
    )
