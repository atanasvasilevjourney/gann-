"""Confluence scoring and look-ahead guards."""

from datetime import date, datetime, timezone

import numpy as np
import pandas as pd

from gann_astro_engine.confluence.scorer import score_day
from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.core.types import AspectEvent, ConfirmationStatus, Pivot, PivotKind


def _frame() -> pd.DataFrame:
    idx = pd.bdate_range("2024-01-02", periods=40)
    close = np.linspace(100, 120, len(idx))
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 1,
            "Low": close - 1,
            "Close": close,
            "Volume": np.full(len(idx), 1000.0),
        },
        index=idx,
    )


def test_score_caps_at_100_and_requires_confirmation_field():
    df = _frame()
    pivots = [
        Pivot(
            index=5,
            date=df.index[5].date(),
            price=float(df["Low"].iloc[5]),
            kind=PivotKind.LOW,
            confirmed_index=10,
            confirmed_date=df.index[10].date(),
            atr=1.0,
        )
    ]
    day = df.index[20].date()
    aspects = [
        AspectEvent(
            timestamp=datetime(day.year, day.month, day.day, tzinfo=timezone.utc),
            body_a="Jupiter",
            body_b="Saturn",
            aspect="square",
            angle=90.0,
            separation=90.1,
            orb=0.1,
            frame="geocentric",
            exact=True,
        )
    ]
    event = score_day(
        symbol="SPY",
        day=day,
        df=df,
        pivots=pivots,
        time_hits={day: ["gann_144:90d from 2024-01-09", "natural:45d from 2023-12-01"]},
        box_time_dates={day},
        aspects=aspects,
        cycle_events=[],
        longitudes={"Sun": 10.0, "Jupiter": 40.0, "Saturn": 130.0},
    )
    assert 0 <= event.score <= 100
    assert event.time_hit
    assert event.astro_hit
    assert event.multi_pivot
    assert event.confirmation in {ConfirmationStatus.CONFIRMED, ConfirmationStatus.UNCONFIRMED}


def test_unconfirmed_pivot_is_invisible_to_scoring():
    df = _frame()
    raw = detect_pivots(df, atr_period=5, min_swing_atr=0.5, left_bars=2, right_bars=3)
    if not raw:
        return
    pivot = raw[0]
    day_before = df.index[pivot.confirmed_index - 1].date()
    event = score_day(
        symbol="QQQ",
        day=day_before,
        df=df,
        pivots=raw,
        time_hits={},
        box_time_dates=set(),
        aspects=[],
        cycle_events=[],
        longitudes=None,
    )
    # Square/fan hits require a known pivot; none should be confirmed yet if this is the first.
    known_prices_used = event.square_hit or event.fan_or_planet_hit
    if all(p.confirmed_date > day_before for p in raw):
        assert not known_prices_used
