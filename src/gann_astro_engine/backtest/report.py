"""Save swing backtest summaries as JSON and Markdown."""

from __future__ import annotations

import json
from pathlib import Path

from gann_astro_engine.backtest.metrics import BacktestMetrics


def metrics_row_table(scenarios: list[dict]) -> str:
    lines = [
        "| Starting equity | Risk/trade | Market | Trades | Win% | Avg R | PF | Net % | Net $ | CAGR % | Max DD % | Sharpe |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for sc in scenarios:
        eq = sc["starting_equity"]
        risk = sc["risk_pct"]
        for sym, row in sc["per_symbol"].items():
            lines.append(
                f"| ${eq:,.0f} | {risk*100:.1f}% | {sym} | {row['total_trades']} | "
                f"{row['win_rate']*100:.1f}% | {row['avg_r']:.2f} | {row['profit_factor']:.2f} | "
                f"{row['net_return_pct']:.2f}% | ${row['net_pnl_cash']:,.2f} | "
                f"{row['cagr_pct']:.2f}% | {row['max_drawdown_pct']:.2f}% | {row['sharpe_ratio']:.2f} |"
            )
        comb = sc["combined"]
        lines.append(
            f"| ${eq:,.0f} | {risk*100:.1f}% | **COMBINED** | {comb['total_trades']} | "
            f"{comb['win_rate']*100:.1f}% | {comb['avg_r']:.2f} | {comb['profit_factor']:.2f} | "
            f"{comb['net_return_pct']:.2f}% | ${comb['net_pnl_cash']:,.2f} | "
            f"{comb['cagr_pct']:.2f}% | {comb['max_drawdown_pct']:.2f}% | {comb['sharpe_ratio']:.2f} |"
        )
    return "\n".join(lines)


def pnl_summary_table(scenarios: list[dict]) -> str:
    """Focused table: how much money at each equity × risk."""
    lines = [
        "| Account | Risk/trade | COMBINED net P&L | COMBINED return % | Max DD % |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for sc in scenarios:
        c = sc["combined"]
        lines.append(
            f"| ${sc['starting_equity']:,.0f} | {sc['risk_pct']*100:.1f}% | "
            f"${c['net_pnl_cash']:,.2f} | {c['net_return_pct']:.2f}% | {c['max_drawdown_pct']:.2f}% |"
        )
    return "\n".join(lines)


def write_report(payload: dict, reports_dir: Path, stem: str = "swing_backtest") -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / f"{stem}.json"
    md_path = reports_dir / f"{stem}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md = [
        "# Gann & Astro A+ swing backtest",
        "",
        f"Period: **{payload['period']['start']}** → **{payload['period']['end']}**",
        f"Primary grade filter: **{payload.get('grade', 'A+')}**",
        "",
        "## Dollar P&L summary (combined across markets)",
        "",
        pnl_summary_table(payload["scenarios"]),
        "",
        "## Per-market detail",
        "",
        metrics_row_table(payload["scenarios"]),
        "",
        "## Buy & hold (same windows, close-to-close %)",
        "",
    ]
    for sym, ret in payload.get("buy_and_hold_pct", {}).items():
        md.append(f"- **{sym}**: {ret:.2f}%")
    md.append("")
    md.append("## Grade comparison (combined, same scenario grid)")
    md.append("")
    compare = payload.get("grade_comparison_combined") or {}
    for grade, row in compare.items():
        md.append(
            f"- **{grade}**: {row.get('total_trades', 0)} trades, "
            f"net {row.get('net_return_pct', 0):.2f}%, "
            f"max DD {row.get('max_drawdown_pct', 0):.2f}%"
        )
    if payload.get("data_feeds"):
        md.append("")
        md.append("## Data feeds")
        md.append("")
        for sym, meta in payload.get("data_feeds", {}).items():
            md.append(
                f"- **{sym}**: {meta['feed']}, {meta['bars']} bars "
                f"({meta['first']} → {meta['last']})"
            )
    md.append("")
    md.append(
        "_Execution: non-repainting pivots, walk-forward confluence, "
        "next-bar open entry, ATR + Square-of-Nine invalidation stops, "
        "2R targets with breakeven trail after 1R. Includes slippage and commission._"
    )
    md_path.write_text("\n".join(md), encoding="utf-8")
    return json_path, md_path