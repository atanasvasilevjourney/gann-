"""Swing backtest: no-lookahead, PnL math, CLI smoke."""

from __future__ import annotations

from datetime import date, datetime, timezone
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from gann_astro_engine.backtest.signals import SignalGrade, classify_setup
from gann_astro_engine.backtest.swing_backtest import (
    SwingBacktestConfig,
    _stop_and_target,
    walkforward_score_bar,
)
from gann_astro_engine.cli import app
from gann_astro_engine.confluence.scorer import build_time_targets
from gann_astro_engine.core.pivots import detect_pivots, pivots_known_on
from gann_astro_engine.core.types import (
    AspectEvent,
    ConfirmationStatus,
    ConfluenceEvent,
    Pivot,
    PivotKind,
)
from gann_astro_engine.technical.trend import snapshot_trend


def _synthetic_df(n: int = 320, seed: int = 7) -> pd.DataFrame:
    idx = pd.bdate_range("2022-01-03", periods=n)
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0, 0.8, len(idx)))
    close = np.maximum(close, 10)
    high = close + rng.uniform(0.2, 1.2, len(idx))
    low = close - rng.uniform(0.2, 1.2, len(idx))
    return pd.DataFrame(
        {
            "Open": close,
            "High": high,
            "Low": low,
            "Close": close,
            "Volume": rng.integers(800, 2000, len(idx)),
        },
        index=idx,
    )


def test_future_pivot_not_used_in_time_targets():
    df = _synthetic_df(80)
    pivots = detect_pivots(df, atr_period=5, min_swing_atr=0.3, left_bars=2, right_bars=2)
    if len(pivots) < 2:
        pytest.skip("need pivots")
    early = pd.Timestamp(df.index[30]).date()
    known = pivots_known_on(pivots, early)
    full_targets = build_time_targets(pivots[-4:], pd.Timestamp(df.index[-1]).date())
    walk_targets = build_time_targets(known[-4:], pd.Timestamp(df.index[-1]).date())
    # Any target citing an anchor confirmed after `early` must not appear in walk-forward set.
    for hits in walk_targets.values():
        for hit in hits:
            anchor = hit.split(" from ")[-1]
            anchor_date = date.fromisoformat(anchor)
            assert anchor_date <= early or all(p.confirmed_date <= early for p in pivots if p.date == anchor_date)
    future_anchors = {p.date for p in pivots if p.confirmed_date > early}
    for hits in walk_targets.values():
        for hit in hits:
            anchor = hit.split(" from ")[-1]
            assert date.fromisoformat(anchor) not in future_anchors


def test_walkforward_score_uses_truncated_frame():
    df = _synthetic_df(60)
    pivots = detect_pivots(df, atr_period=5, min_swing_atr=0.2, left_bars=2, right_bars=2)
    event = walkforward_score_bar(
        symbol="TEST",
        bar_index=40,
        df=df,
        all_pivots=pivots,
        aspects=[],
        cycle_events=[],
        lon_index=None,
        forecast_end=df.index[-1].date(),
        square_touch_pct=0.35,
        fan_touch_atr=0.35,
    )
    assert event.date == df.index[40].date()
    assert not event.forward


def test_a_plus_requires_confirmation_and_layers():
    df = _synthetic_df(30)
    trend = snapshot_trend(df)
    pivot = Pivot(
        index=10,
        date=df.index[10].date(),
        price=95.0,
        kind=PivotKind.LOW,
        confirmed_index=13,
        confirmed_date=df.index[13].date(),
        atr=1.0,
    )
    base = ConfluenceEvent(
        date=df.index[20].date(),
        symbol="X",
        score=80,
        time_hit=True,
        astro_hit=True,
        square_hit=True,
        fan_or_planet_hit=False,
        confirmation=ConfirmationStatus.CONFIRMED,
    )
    grade, direction = classify_setup(base, known_pivots=[pivot], trend=trend)
    assert grade == SignalGrade.A_PLUS
    assert direction == "long"

    unconfirmed = base.model_copy(update={"confirmation": ConfirmationStatus.UNCONFIRMED})
    grade2, _ = classify_setup(unconfirmed, known_pivots=[pivot], trend=trend)
    assert grade2 == SignalGrade.UNCONFIRMED_HIGH


def test_stop_target_risk_positive():
    stop, target, risk = _stop_and_target("long", 100.0, 2.0, None, SwingBacktestConfig())
    assert stop < 100.0 < target
    assert risk > 0
    stop_s, target_s, risk_s = _stop_and_target("short", 100.0, 2.0, None, SwingBacktestConfig())
    assert target_s < 100.0 < stop_s
    assert risk_s > 0


def test_cli_swing_backtest_command(tmp_path):
    runner = CliRunner()
    df = _synthetic_df(280)

    def fake_load(symbol, start=None, end=None, interval="1d"):
        return df

    fake_report = {
        "period": {"start": "2024-01-01", "end": "2026-01-01"},
        "grade": "B",
        "data_feeds": {},
        "buy_and_hold_pct": {"SPY": 5.0},
        "grade_comparison_combined": {},
        "scenarios": [
            {
                "starting_equity": 10_000.0,
                "risk_pct": 0.005,
                "per_symbol": {
                    "SPY": {
                        "total_trades": 3,
                        "win_rate": 0.33,
                        "avg_r": -0.1,
                        "profit_factor": 0.8,
                        "net_return_pct": -1.0,
                        "net_pnl_cash": -100.0,
                        "cagr_pct": -0.5,
                        "max_drawdown_pct": -3.0,
                        "sharpe_ratio": -0.2,
                    }
                },
                "combined": {
                    "total_trades": 3,
                    "win_rate": 0.33,
                    "avg_r": -0.1,
                    "profit_factor": 0.8,
                    "net_return_pct": -1.0,
                    "net_pnl_cash": -100.0,
                    "cagr_pct": -0.5,
                    "max_drawdown_pct": -3.0,
                    "sharpe_ratio": -0.2,
                },
            }
        ],
    }

    with patch(
        "gann_astro_engine.backtest.swing_backtest.run_multi_market_backtest",
        return_value=fake_report,
    ):
        result = runner.invoke(
                app,
                [
                    "swing-backtest",
                    "--symbols",
                    "SPY",
                    "--years",
                    "2",
                    "--grade",
                    "B",
                    "--reports-dir",
                    str(tmp_path),
                ],
        )
    assert result.exit_code == 0, result.stdout + str(result.exception)
    assert (tmp_path / "swing_backtest.json").exists()
    assert (tmp_path / "swing_backtest.md").exists()
    assert "Swing backtest" in result.stdout or "COMBINED" in result.stdout