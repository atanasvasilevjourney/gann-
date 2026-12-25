"""Portfolio and trade-list performance metrics."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class TradeRecord:
    symbol: str
    entry_date: str
    exit_date: str
    direction: str
    grade: str
    entry_price: float
    exit_price: float
    stop_price: float
    r_multiple: float
    pnl_pct: float
    pnl_cash: float
    bars_held: int
    exit_reason: str


@dataclass
class BacktestMetrics:
    symbol: str
    grade_filter: str
    start_date: str
    end_date: str
    starting_equity: float
    risk_pct: float
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    avg_r: float = 0.0
    profit_factor: float = 0.0
    expectancy_r: float = 0.0
    net_return_pct: float = 0.0
    net_pnl_cash: float = 0.0
    ending_equity: float = 0.0
    cagr_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    commission_per_side_bps: float = 0.0
    slippage_bps: float = 0.0
    trades: list[TradeRecord] = field(default_factory=list)


def _max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    peak = equity.cummax()
    dd = (equity - peak) / peak
    return float(dd.min()) * 100.0


def _cagr(start_equity: float, end_equity: float, years: float) -> float:
    if start_equity <= 0 or years <= 0:
        return 0.0
    return (float(end_equity / start_equity) ** (1.0 / years) - 1.0) * 100.0


def _sharpe(daily_returns: pd.Series, periods: int = 252) -> float:
    if daily_returns.empty or daily_returns.std() == 0:
        return 0.0
    return float(np.sqrt(periods) * daily_returns.mean() / daily_returns.std())


def summarize_trades(
    *,
    symbol: str,
    grade_filter: str,
    equity_curve: pd.Series,
    trades: list[TradeRecord],
    starting_equity: float,
    risk_pct: float,
    commission_bps: float,
    slippage_bps: float,
) -> BacktestMetrics:
    ending = float(equity_curve.iloc[-1]) if len(equity_curve) else starting_equity
    rs = np.array([t.r_multiple for t in trades], dtype=float)
    wins = int((rs > 0).sum()) if len(rs) else 0
    losses = int((rs <= 0).sum()) if len(rs) else 0
    gross_win = sum(t.pnl_cash for t in trades if t.pnl_cash > 0)
    gross_loss = abs(sum(t.pnl_cash for t in trades if t.pnl_cash < 0))
    pf = float(gross_win / gross_loss) if gross_loss > 0 else float("inf") if gross_win > 0 else 0.0

    if len(equity_curve) > 1:
        daily = equity_curve.pct_change().dropna()
        years = max((equity_curve.index[-1] - equity_curve.index[0]).days / 365.25, 1 / 365.25)
    else:
        daily = pd.Series(dtype=float)
        years = 1.0

    return BacktestMetrics(
        symbol=symbol,
        grade_filter=grade_filter,
        start_date=str(equity_curve.index[0].date()) if len(equity_curve) else "",
        end_date=str(equity_curve.index[-1].date()) if len(equity_curve) else "",
        starting_equity=starting_equity,
        risk_pct=risk_pct,
        total_trades=len(trades),
        wins=wins,
        losses=losses,
        win_rate=float(wins / len(trades)) if trades else 0.0,
        avg_r=float(rs.mean()) if len(rs) else 0.0,
        profit_factor=pf,
        expectancy_r=float(rs.mean()) if len(rs) else 0.0,
        net_return_pct=(ending / starting_equity - 1.0) * 100.0,
        net_pnl_cash=ending - starting_equity,
        ending_equity=ending,
        cagr_pct=_cagr(starting_equity, ending, years),
        max_drawdown_pct=_max_drawdown(equity_curve),
        sharpe_ratio=_sharpe(daily),
        commission_per_side_bps=commission_bps,
        slippage_bps=slippage_bps,
        trades=trades,
    )


def compound_metrics_from_trades(
    *,
    symbol: str,
    grade_filter: str,
    template_trades: list[TradeRecord],
    equity_curve_index: pd.DatetimeIndex,
    starting_equity: float,
    risk_pct: float,
    commission_bps: float,
    slippage_bps: float,
) -> BacktestMetrics:
    """Re-apply stored R-multiples with compounding for a new account size / risk."""
    equity = starting_equity
    rebuilt: list[TradeRecord] = []
    curve_vals: list[float] = []
    curve_idx: list[pd.Timestamp] = []
    ordered = sorted(template_trades, key=lambda t: (t.entry_date, t.exit_date))
    for t in ordered:
        risk_cash = equity * risk_pct
        pnl = t.r_multiple * risk_cash
        equity += pnl
        rebuilt.append(
            TradeRecord(
                symbol=t.symbol,
                entry_date=t.entry_date,
                exit_date=t.exit_date,
                direction=t.direction,
                grade=t.grade,
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                stop_price=t.stop_price,
                r_multiple=t.r_multiple,
                pnl_pct=pnl / starting_equity * 100.0,
                pnl_cash=pnl,
                bars_held=t.bars_held,
                exit_reason=t.exit_reason,
            )
        )
        curve_vals.append(equity)
        curve_idx.append(pd.Timestamp(t.exit_date))

    if curve_idx:
        curve = pd.Series(curve_vals, index=pd.DatetimeIndex(curve_idx)).reindex(
            equity_curve_index, method="ffill"
        )
        curve = curve.fillna(starting_equity)
    else:
        curve = pd.Series(starting_equity, index=equity_curve_index)

    return summarize_trades(
        symbol=symbol,
        grade_filter=grade_filter,
        equity_curve=curve,
        trades=rebuilt,
        starting_equity=starting_equity,
        risk_pct=risk_pct,
        commission_bps=commission_bps,
        slippage_bps=slippage_bps,
    )


def combine_metrics(rows: list[BacktestMetrics], label: str = "PORTFOLIO") -> BacktestMetrics:
    """Merge per-symbol runs that share equity sizing into one summary."""
    if not rows:
        return BacktestMetrics(symbol=label, grade_filter="", starting_equity=0.0, risk_pct=0.0)
    trades: list[TradeRecord] = []
    for row in rows:
        trades.extend(row.trades)
    trades.sort(key=lambda t: t.entry_date)
    start_eq = rows[0].starting_equity
    risk = rows[0].risk_pct
    equity = start_eq
    equity_points: list[tuple[pd.Timestamp, float]] = []
    if trades:
        for t in trades:
            equity += t.pnl_cash
            equity_points.append((pd.Timestamp(t.exit_date), equity))
    curve = pd.Series(
        [p[1] for p in equity_points],
        index=pd.DatetimeIndex([p[0] for p in equity_points]),
    )
    if curve.empty:
        curve = pd.Series([start_eq], index=pd.DatetimeIndex([pd.Timestamp(rows[0].start_date)]))
    return summarize_trades(
        symbol=label,
        grade_filter=rows[0].grade_filter,
        equity_curve=curve,
        trades=trades,
        starting_equity=start_eq,
        risk_pct=risk,
        commission_bps=rows[0].commission_per_side_bps,
        slippage_bps=rows[0].slippage_bps,
    )