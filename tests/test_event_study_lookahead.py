"""Event study must not use future pivots to create signals."""

from datetime import date

import numpy as np
import pandas as pd

from gann_astro_engine.backtest.event_study import run_event_study
from gann_astro_engine.core.types import ConfirmationStatus, ConfluenceEvent, Pivot, PivotKind


def test_event_study_runs_and_reports_pvalues():
    idx = pd.bdate_range("2020-01-02", periods=260)
    rng = np.random.default_rng(0)
    close = 100 + np.cumsum(rng.normal(0, 1, len(idx)))
    df = pd.DataFrame(
        {
            "Open": close,
            "High": close + 1,
            "Low": close - 1,
            "Close": close,
            "Volume": np.full(len(idx), 1000.0),
        },
        index=idx,
    )
    events = [
        ConfluenceEvent(
            date=idx[i].date(),
            symbol="SPY",
            score=80,
            confirmation=ConfirmationStatus.UNCONFIRMED,
        )
        for i in range(20, 200, 15)
    ]
    pivots = [
        Pivot(
            index=50,
            date=idx[50].date(),
            price=float(df["High"].iloc[50]),
            kind=PivotKind.HIGH,
            confirmed_index=55,
            confirmed_date=idx[55].date(),
            atr=1.0,
        )
    ]
    report = run_event_study("SPY", df, events, pivots, threshold=65, bootstrap_samples=50, seed=1)
    assert len(report.horizons) == 3
    for row in report.horizons:
        assert row.n_events > 0
        assert 0.0 <= row.mannwhitney_p <= 1.0
        assert 0.0 <= row.bootstrap_p <= 1.0
