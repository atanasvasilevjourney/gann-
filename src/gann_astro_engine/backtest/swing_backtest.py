"""Walk-forward swing backtest for Gann & astro confluence signals (no repaint)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

import numpy as np
import pandas as pd

from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.cycles import cycle_events_on_date, detect_cycle_events
from gann_astro_engine.astro.ephemeris import longitude_table
from gann_astro_engine.backtest.metrics import BacktestMetrics, TradeRecord, summarize_trades
from gann_astro_engine.backtest.signals import SignalGrade, classify_setup
from gann_astro_engine.confluence.scorer import build_time_targets, score_day
from gann_astro_engine.config import load_config
from gann_astro_engine.core.pivots import detect_pivots, pivots_known_on
from gann_astro_engine.core.scaling import atr
from gann_astro_engine.core.types import AspectEvent, CycleEvent, Pivot, PivotKind
from gann_astro_engine.data.market_loader import load_ohlcv
from gann_astro_engine.gann.gann_box import project_boxes, time_division_dates
from gann_astro_engine.gann.square_of_nine import project_price_levels
from gann_astro_engine.technical.trend import add_trend_columns, snapshot_trend


@dataclass
class AstroContext:
    aspects: list[AspectEvent]
    cycle_events: list[CycleEvent]
    lon_index: pd.DataFrame


def build_astro_context(start: date, end: date) -> AstroContext:
    aspect_cfg = load_config().get("aspects", {})
    table = longitude_table(start, end, hour_utc=0)
    lon_index = table.copy()
    lon_index.index = pd.to_datetime(lon_index.index)
    aspects = detect_aspects(
        start,
        end,
        inner_orb=float(aspect_cfg.get("inner_orb_deg", 1.0)),
        outer_orb=float(aspect_cfg.get("outer_orb_deg", 0.5)),
        table=table,
    )
    cycles = detect_cycle_events(table=table)
    return AstroContext(aspects=aspects, cycle_events=cycles, lon_index=lon_index)


@dataclass
class SwingBacktestConfig:
    start_equity: float = 10_000.0
    risk_pct: float = 0.01
    grade: SignalGrade = SignalGrade.A_PLUS
    entry_on: str = "next_open"  # next_open | bar_close
    commission_bps: float = 1.0
    slippage_bps: float = 5.0
    stop_atr_mult: float = 2.0
    target_r: float = 2.0
    trail_after_r: float = 1.0
    max_bars_in_trade: int = 40
    min_bars_between_trades: int = 5
    warmup_bars: int = 220
    min_score_a: int = 65
    min_score_a_plus: int = 75
    square_touch_pct: float = 0.35
    fan_touch_atr: float = 0.35


@dataclass
class OpenPosition:
    direction: str
    entry_index: int
    entry_price: float
    stop_price: float
    initial_risk: float
    target_price: float
    grade: str
    trail_active: bool = False


def _box_dates_for_pivots(pivots: list[Pivot]) -> set[date]:
    if len(pivots) < 2:
        return set()
    a, b = pivots[-2], pivots[-1]
    dates: set[date] = set()
    for box in project_boxes(a.date, a.price, b.date, b.price, extension_cycles=2):
        dates.update(time_division_dates(box))
    return dates


def walkforward_score_bar(
    *,
    symbol: str,
    bar_index: int,
    df: pd.DataFrame,
    all_pivots: list[Pivot],
    aspects: list[AspectEvent],
    cycle_events: list[CycleEvent],
    lon_index: pd.DataFrame | None,
    forecast_end: date,
    square_touch_pct: float,
    fan_touch_atr: float,
):
    """Score one bar using only pivots confirmed on or before this bar."""
    day = pd.Timestamp(df.index[bar_index]).date()
    known = pivots_known_on(all_pivots, day)
    anchor_pivots = known[-4:] if len(known) > 4 else known
    time_hits = build_time_targets(anchor_pivots, forecast_end)
    box_dates = _box_dates_for_pivots(known)

    longitudes = None
    if lon_index is not None:
        stamp = pd.Timestamp(day)
        if stamp in lon_index.index:
            row = lon_index.loc[stamp]
            longitudes = {
                col[4:-4]: float(row[col])
                for col in lon_index.columns
                if col.startswith("geo_") and col.endswith("_lon")
            }

    return score_day(
        symbol=symbol,
        day=day,
        df=df.iloc[: bar_index + 1],
        pivots=all_pivots,
        time_hits=time_hits,
        box_time_dates=box_dates,
        aspects=aspects,
        cycle_events=cycle_events,
        longitudes=longitudes,
        threshold_touch_pct=square_touch_pct,
        fan_touch_atr=fan_touch_atr,
    )


def _stop_and_target(
    direction: str,
    entry: float,
    bar_atr: float,
    pivot: Pivot | None,
    cfg: SwingBacktestConfig,
) -> tuple[float, float, float]:
    """Return stop, target, and risk per share (initial R distance)."""
    atr_stop = cfg.stop_atr_mult * max(bar_atr, entry * 1e-6)
    if direction == "long":
        swing_inv = (pivot.price - 0.5 * bar_atr) if pivot and pivot.kind == PivotKind.LOW else entry - atr_stop
        stop = min(entry - atr_stop, swing_inv)
        if pivot and pivot.kind == PivotKind.LOW:
            levels = project_price_levels(pivot.price, turns=1)
            below = [lv.price for lv in levels if lv.price < entry and lv.direction == "down"]
            if below:
                sq_stop = max(below)
                stop = min(stop, sq_stop - 0.25 * bar_atr)
        risk = entry - stop
        target = entry + cfg.target_r * risk
    else:
        swing_inv = (pivot.price + 0.5 * bar_atr) if pivot and pivot.kind == PivotKind.HIGH else entry + atr_stop
        stop = max(entry + atr_stop, swing_inv)
        if pivot and pivot.kind == PivotKind.HIGH:
            levels = project_price_levels(pivot.price, turns=1)
            above = [lv.price for lv in levels if lv.price > entry and lv.direction == "up"]
            if above:
                sq_stop = min(above)
                stop = max(stop, sq_stop + 0.25 * bar_atr)
        risk = stop - entry
        target = entry - cfg.target_r * risk
    risk = max(risk, entry * 1e-6)
    return stop, target, risk


def _apply_costs(price: float, bps: float, side: str, direction: str) -> float:
    slip = bps / 10_000.0
    if side == "entry":
        return price * (1 + slip) if direction == "long" else price * (1 - slip)
    return price * (1 - slip) if direction == "long" else price * (1 + slip)


def _simulate_symbol(
    symbol: str,
    df: pd.DataFrame,
    cfg: SwingBacktestConfig,
    *,
    aspects: list[AspectEvent],
    cycle_events: list[CycleEvent],
    lon_index: pd.DataFrame | None,
    allowed_grades: set[SignalGrade],
) -> tuple[pd.Series, list[TradeRecord]]:
    pivot_cfg = load_config().get("pivots", {})
    all_pivots = detect_pivots(
        df,
        atr_period=int(pivot_cfg.get("atr_period", 14)),
        min_swing_atr=float(pivot_cfg.get("min_swing_atr", 3.0)),
        left_bars=int(pivot_cfg.get("left_bars", 5)),
        right_bars=int(pivot_cfg.get("right_bars", 5)),
    )
    atr_series = atr(df)
    trend_df = add_trend_columns(df)
    forecast_end = pd.Timestamp(df.index[-1]).date()

    aspects_by_day: dict[date, list[AspectEvent]] = {}
    for asp in aspects:
        aspects_by_day.setdefault(asp.timestamp.date(), []).append(asp)

    known_count = -1
    time_hits: dict[date, list[str]] = {}
    box_dates: set[date] = set()

    equity = cfg.start_equity
    equity_curve = pd.Series(index=df.index, dtype=float)
    equity_curve.iloc[:] = np.nan
    trades: list[TradeRecord] = []
    position: OpenPosition | None = None
    last_exit_index = -cfg.min_bars_between_trades

    for i in range(len(df)):
        equity_curve.iloc[i] = equity
        if i < cfg.warmup_bars:
            continue

        bar_low = float(df["Low"].iloc[i])
        bar_high = float(df["High"].iloc[i])
        bar_close = float(df["Close"].iloc[i])

        if position is not None:
            exit_price = None
            reason = ""
            if position.direction == "long":
                if bar_low <= position.stop_price:
                    exit_price = position.stop_price
                    reason = "stop"
                elif bar_high >= position.target_price:
                    exit_price = position.target_price
                    reason = "target"
            else:
                if bar_high >= position.stop_price:
                    exit_price = position.stop_price
                    reason = "stop"
                elif bar_low <= position.target_price:
                    exit_price = position.target_price
                    reason = "target"

            if exit_price is None and i - position.entry_index >= cfg.max_bars_in_trade:
                exit_price = bar_close
                reason = "time_stop"

            # Trailing: raise stop after trail_after_r
            if position is not None and exit_price is None:
                move = (
                    bar_close - position.entry_price
                    if position.direction == "long"
                    else position.entry_price - bar_close
                )
                if move >= cfg.trail_after_r * position.initial_risk:
                    position.trail_active = True
                    if position.direction == "long":
                        position.stop_price = max(position.stop_price, position.entry_price)
                    else:
                        position.stop_price = min(position.stop_price, position.entry_price)

            if exit_price is not None:
                exit_px = _apply_costs(exit_price, cfg.slippage_bps + cfg.commission_bps, "exit", position.direction)
                risk_cash = equity * cfg.risk_pct
                shares = risk_cash / position.initial_risk
                pnl = (exit_px - position.entry_price) * shares
                if position.direction == "short":
                    pnl = (position.entry_price - exit_px) * shares
                r_mult = pnl / risk_cash if risk_cash > 0 else 0.0
                equity += pnl
                trades.append(
                    TradeRecord(
                        symbol=symbol,
                        entry_date=str(pd.Timestamp(df.index[position.entry_index]).date()),
                        exit_date=str(pd.Timestamp(df.index[i]).date()),
                        direction=position.direction,
                        grade=position.grade,
                        entry_price=position.entry_price,
                        exit_price=exit_px,
                        stop_price=position.stop_price,
                        r_multiple=r_mult,
                        pnl_pct=pnl / cfg.start_equity * 100.0,
                        pnl_cash=pnl,
                        bars_held=i - position.entry_index,
                        exit_reason=reason,
                    )
                )
                position = None
                last_exit_index = i
            continue

        if i >= len(df) - 1:
            continue
        if i - last_exit_index < cfg.min_bars_between_trades:
            continue

        day = pd.Timestamp(df.index[i]).date()
        known = pivots_known_on(all_pivots, day)
        if len(known) != known_count:
            known_count = len(known)
            anchor_pivots = known[-4:] if len(known) > 4 else known
            time_hits = build_time_targets(anchor_pivots, forecast_end)
            box_dates = _box_dates_for_pivots(known)

        has_cycles = bool(cycle_events_on_date(cycle_events, day))
        if (
            day not in time_hits
            and day not in box_dates
            and day not in aspects_by_day
            and not has_cycles
        ):
            continue

        longitudes = None
        if lon_index is not None:
            stamp = pd.Timestamp(day)
            if stamp in lon_index.index:
                row = lon_index.loc[stamp]
                longitudes = {
                    col[4:-4]: float(row[col])
                    for col in lon_index.columns
                    if col.startswith("geo_") and col.endswith("_lon")
                }

        event = score_day(
            symbol=symbol,
            day=day,
            df=df.iloc[: i + 1],
            pivots=all_pivots,
            time_hits=time_hits,
            box_time_dates=box_dates,
            aspects=aspects,
            cycle_events=cycle_events,
            longitudes=longitudes,
            threshold_touch_pct=cfg.square_touch_pct,
            fan_touch_atr=cfg.fan_touch_atr,
        )
        trend = snapshot_trend(trend_df.iloc[: i + 1])
        grade, direction = classify_setup(
            event,
            known_pivots=known,
            trend=trend,
            min_score_a=cfg.min_score_a,
            min_score_a_plus=cfg.min_score_a_plus,
        )
        if grade not in allowed_grades or direction is None:
            continue

        if cfg.entry_on == "bar_close":
            raw_entry = bar_close
            entry_index = i
        else:
            entry_index = i + 1
            raw_entry = float(df["Open"].iloc[entry_index])

        entry = _apply_costs(raw_entry, cfg.slippage_bps + cfg.commission_bps, "entry", direction)
        bar_atr = float(atr_series.iloc[i])
        pivot = known[-1] if known else None
        stop, target, risk = _stop_and_target(direction, entry, bar_atr, pivot, cfg)
        if risk <= 0:
            continue
        position = OpenPosition(
            direction=direction,
            entry_index=entry_index,
            entry_price=entry,
            stop_price=stop,
            initial_risk=risk,
            target_price=target,
            grade=grade.value,
        )
        equity_curve.iloc[i:] = equity

    equity_curve = equity_curve.ffill().fillna(cfg.start_equity)
    return equity_curve, trades


def run_swing_backtest(
    symbol: str,
    start: date,
    end: date,
    cfg: SwingBacktestConfig,
    *,
    allowed_grades: Iterable[SignalGrade] | None = None,
    interval: str = "1d",
    astro: AstroContext | None = None,
) -> tuple[BacktestMetrics, pd.DataFrame]:
    grades = set(allowed_grades) if allowed_grades is not None else {cfg.grade}
    df = load_ohlcv(symbol, start=start, end=end, interval=interval)
    ctx = astro or build_astro_context(start, end)

    curve, trades = _simulate_symbol(
        symbol,
        df,
        cfg,
        aspects=ctx.aspects,
        cycle_events=ctx.cycle_events,
        lon_index=ctx.lon_index,
        allowed_grades=grades,
    )
    metrics = summarize_trades(
        symbol=symbol,
        grade_filter=",".join(sorted(g.value for g in grades)),
        equity_curve=curve,
        trades=trades,
        starting_equity=cfg.start_equity,
        risk_pct=cfg.risk_pct,
        commission_bps=cfg.commission_bps,
        slippage_bps=cfg.slippage_bps,
    )
    return metrics, df


def buy_and_hold_return(df: pd.DataFrame) -> float:
    if len(df) < 2:
        return 0.0
    c0 = float(df["Close"].iloc[0])
    c1 = float(df["Close"].iloc[-1])
    return (c1 / c0 - 1.0) * 100.0


def random_baseline_trades(
    symbol: str,
    df: pd.DataFrame,
    n_trades: int,
    cfg: SwingBacktestConfig,
    seed: int = 42,
) -> BacktestMetrics:
    """Match trade count with random entries for comparison."""
    rng = np.random.default_rng(seed)
    eligible = list(range(cfg.warmup_bars, len(df) - cfg.max_bars_in_trade - 1))
    if not eligible or n_trades <= 0:
        curve = pd.Series([cfg.start_equity], index=df.index[:1])
        return summarize_trades(
            symbol=f"{symbol}_random",
            grade_filter="random",
            equity_curve=curve,
            trades=[],
            starting_equity=cfg.start_equity,
            risk_pct=cfg.risk_pct,
            commission_bps=cfg.commission_bps,
            slippage_bps=cfg.slippage_bps,
        )
    picks = sorted(rng.choice(eligible, size=min(n_trades, len(eligible)), replace=False))
    atr_series = atr(df)
    equity = cfg.start_equity
    trades: list[TradeRecord] = []
    curve_vals = []
    curve_idx = []
    for i in picks:
        direction = "long" if rng.random() > 0.5 else "short"
        entry = float(df["Open"].iloc[i + 1])
        entry = _apply_costs(entry, cfg.slippage_bps + cfg.commission_bps, "entry", direction)
        bar_atr = float(atr_series.iloc[i])
        stop, target, risk = _stop_and_target(direction, entry, bar_atr, None, cfg)
        exit_i = min(i + 1 + cfg.max_bars_in_trade, len(df) - 1)
        window = df.iloc[i + 1 : exit_i + 1]
        exit_px = float(window["Close"].iloc[-1])
        exit_px = _apply_costs(exit_px, cfg.slippage_bps + cfg.commission_bps, "exit", direction)
        risk_cash = equity * cfg.risk_pct
        shares = risk_cash / risk
        pnl = (exit_px - entry) * shares if direction == "long" else (entry - exit_px) * shares
        equity += pnl
        trades.append(
            TradeRecord(
                symbol=symbol,
                entry_date=str(pd.Timestamp(df.index[i + 1]).date()),
                exit_date=str(pd.Timestamp(window.index[-1]).date()),
                direction=direction,
                grade="random",
                entry_price=entry,
                exit_price=exit_px,
                stop_price=stop,
                r_multiple=pnl / risk_cash if risk_cash else 0.0,
                pnl_pct=pnl / cfg.start_equity * 100.0,
                pnl_cash=pnl,
                bars_held=len(window),
                exit_reason="random_hold",
            )
        )
        curve_vals.append(equity)
        curve_idx.append(window.index[-1])
    curve = pd.Series(curve_vals, index=pd.DatetimeIndex(curve_idx))
    return summarize_trades(
        symbol=f"{symbol}_random",
        grade_filter="random",
        equity_curve=curve,
        trades=trades,
        starting_equity=cfg.start_equity,
        risk_pct=cfg.risk_pct,
        commission_bps=cfg.commission_bps,
        slippage_bps=cfg.slippage_bps,
    )


DEFAULT_SWING_SYMBOLS = ("GOLD", "US100", "SPY", "BTC/USDT")


def run_multi_market_backtest(
    symbols: list[str],
    start: date,
    end: date,
    *,
    starting_equities: tuple[float, ...] = (10_000.0, 100_000.0),
    risk_pcts: tuple[float, ...] = (0.005, 0.01),
    grade: SignalGrade = SignalGrade.A_PLUS,
    compare_grades: bool = True,
) -> dict:
    """Run grid of equity × risk for each symbol; return nested report dict."""
    from gann_astro_engine.backtest.metrics import combine_metrics

    conf = load_config().get("confluence", {})
    report: dict = {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "grade": grade.value,
        "data_feeds": {},
        "scenarios": [],
        "buy_and_hold_pct": {},
        "grade_comparison_combined": {},
    }
    for sym in symbols:
        df = load_ohlcv(sym, start=start, end=end, interval="1d")
        report["buy_and_hold_pct"][sym] = buy_and_hold_return(df)
        feed = "ccxt/Binance" if "/" in sym else "yfinance"
        report["data_feeds"][sym] = {
            "feed": feed,
            "bars": len(df),
            "first": str(pd.Timestamp(df.index[0]).date()),
            "last": str(pd.Timestamp(df.index[-1]).date()),
        }

    from gann_astro_engine.backtest.metrics import compound_metrics_from_trades

    base_equity = starting_equities[0]
    base_risk = risk_pcts[0]
    base_by_symbol: dict[str, BacktestMetrics] = {}
    index_by_symbol: dict[str, pd.DatetimeIndex] = {}

    astro_ctx = build_astro_context(start, end)

    def _run_grade(g: SignalGrade) -> dict[str, BacktestMetrics]:
        out: dict[str, BacktestMetrics] = {}
        for sym in symbols:
            cfg = SwingBacktestConfig(
                start_equity=base_equity,
                risk_pct=base_risk,
                grade=g,
                square_touch_pct=float(conf.get("square_touch_pct", 0.35)),
                fan_touch_atr=float(conf.get("fan_touch_atr", 0.35)),
            )
            metrics, frame = run_swing_backtest(
                sym, start, end, cfg, allowed_grades={g}, astro=astro_ctx
            )
            out[sym] = metrics
            index_by_symbol[sym] = frame.index
        return out

    base_by_symbol = _run_grade(grade)

    if compare_grades:
        for alt in (SignalGrade.A, SignalGrade.B, SignalGrade.UNCONFIRMED_HIGH):
            alt_map = _run_grade(alt)
            report["grade_comparison_combined"][alt.value] = _metrics_to_dict(
                combine_metrics(list(alt_map.values()), label=f"COMBINED_{alt.value}")
            )

    for start_eq in starting_equities:
        for risk in risk_pcts:
            scenario_key = f"equity_{int(start_eq)}_risk_{risk}"
            scenario_rows: list[BacktestMetrics] = []
            symbol_metrics: dict = {}
            for sym in symbols:
                base_m = base_by_symbol[sym]
                if start_eq == base_equity and risk == base_risk:
                    symbol_metrics[sym] = base_m
                else:
                    symbol_metrics[sym] = compound_metrics_from_trades(
                        symbol=sym,
                        grade_filter=grade.value,
                        template_trades=base_m.trades,
                        equity_curve_index=index_by_symbol[sym],
                        starting_equity=start_eq,
                        risk_pct=risk,
                        commission_bps=base_m.commission_per_side_bps,
                        slippage_bps=base_m.slippage_bps,
                    )
                scenario_rows.append(symbol_metrics[sym])

            combined = combine_metrics(scenario_rows, label="COMBINED")
            report["scenarios"].append(
                {
                    "key": scenario_key,
                    "starting_equity": start_eq,
                    "risk_pct": risk,
                    "per_symbol": {k: _metrics_to_dict(v) for k, v in symbol_metrics.items()},
                    "combined": _metrics_to_dict(combined),
                }
            )
    return report


def _metrics_to_dict(m: BacktestMetrics) -> dict:
    d = m.__dict__.copy()
    d.pop("trades", None)
    d["trade_count_detail"] = len(m.trades)
    return d