"""Typer CLI for scanning, levels, and event studies."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from gann_astro_engine.backtest.event_study import run_event_study
from gann_astro_engine.chart import build_chart, write_chart
from gann_astro_engine.config import load_config
from gann_astro_engine.confluence.scorer import score_range
from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.data.market_loader import load_ohlcv
from gann_astro_engine.scanner import compute_levels, export_scan, scan_symbol
from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.cycles import detect_cycle_events
from gann_astro_engine.astro.ephemeris import longitude_table

app = typer.Typer(help="W.D. Gann and financial-astrology confluence scanner")
console = Console()


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


@app.command()
def scan(
    symbols: str = typer.Option("QQQ,SPY,IWM,BTC/USDT", help="Comma-separated symbols"),
    start: str = typer.Option("2024-01-01", help="History start YYYY-MM-DD"),
    forecast_end: str = typer.Option("2027-12-31", help="Forecast end YYYY-MM-DD"),
    min_score: int = typer.Option(50, help="Minimum score to print"),
    interval: str = typer.Option("1d", help="Bar interval: 1d, 1wk, 4h, 1h"),
    reports_dir: Path = typer.Option(Path("reports"), help="Output directory"),
) -> None:
    """Scan symbols and project 2026-2027 confluence windows."""
    start_date = _parse_date(start)
    end_date = _parse_date(forecast_end)
    all_events = []
    pivots_by_symbol = {}

    for symbol in [item.strip() for item in symbols.split(",") if item.strip()]:
        console.print(f"[bold]Scanning {symbol}[/bold] ({interval}) ...")
        _, pivots, events = scan_symbol(symbol, start_date, end_date, interval=interval)
        pivots_by_symbol[symbol] = pivots
        all_events.extend(events)

        table = Table(title=f"{symbol} ranked confluence windows")
        table.add_column("Date")
        table.add_column("Score", justify="right")
        table.add_column("Confirm")
        table.add_column("Forward")
        table.add_column("Reasons")
        ranked = sorted(events, key=lambda e: (e.score, e.date), reverse=True)
        shown = 0
        for event in ranked:
            if event.score < min_score:
                continue
            table.add_row(
                event.date.isoformat(),
                str(event.score),
                event.confirmation.value,
                "yes" if event.forward else "no",
                "; ".join(event.reasons[:4]),
            )
            shown += 1
            if shown >= 15:
                break
        console.print(table)
        console.print(f"Pivots detected: {len(pivots)}")

    calendar_path, levels_path = export_scan(all_events, pivots_by_symbol, reports_dir)
    console.print(f"Wrote {calendar_path} and {levels_path}")


@app.command()
def levels(
    symbol: str = typer.Option(..., help="Symbol, e.g. BTC/USDT"),
    anchor_price: float = typer.Option(..., help="Anchor swing price"),
    anchor_date: str = typer.Option(..., help="Anchor date YYYY-MM-DD"),
    as_of: str | None = typer.Option(None, help="As-of date YYYY-MM-DD"),
) -> None:
    """Print Square of Nine, fan, and planetary price levels."""
    payload = compute_levels(
        symbol=symbol,
        anchor_price=anchor_price,
        anchor_date=_parse_date(anchor_date),
        as_of=_parse_date(as_of) if as_of else None,
    )
    console.print(f"[bold]{payload['symbol']}[/bold] last close {payload['last_close']:.4f} on {payload['as_of']}")
    console.print(f"Anchor {payload['anchor_price']} on {payload['anchor_date']}  U={payload['unit_scale']:.4f}")

    sq = Table(title="Square of Nine ladder")
    sq.add_column("Angle")
    sq.add_column("Class")
    sq.add_column("Dir")
    sq.add_column("Price", justify="right")
    for level in payload["square_of_nine"][:24]:
        sq.add_row(f"{level['angle_deg']:.0f}", level["angle_class"], level["direction"], f"{level['price']:.4f}")
    console.print(sq)

    fan = Table(title="Gann Fan rays (as of last bar)")
    fan.add_column("Ray")
    fan.add_column("Price", justify="right")
    for name, price in payload["gann_fan"].items():
        fan.add_row(name, f"{price:.4f}")
    console.print(fan)

    planets = Table(title="Planetary price lines in ±30% band")
    planets.add_column("Body")
    planets.add_column("k")
    planets.add_column("Price", justify="right")
    for line in payload["planetary_price_lines"][:20]:
        planets.add_row(line["body"], str(line["harmonic"]), f"{line['price']:.4f}")
    console.print(planets)


@app.command()
def chart(
    symbol: str = typer.Option("SPY", help="Symbol"),
    start: str = typer.Option("2025-01-01", help="History start YYYY-MM-DD"),
    end: str | None = typer.Option(None, help="History end YYYY-MM-DD"),
    interval: str = typer.Option("1d", help="Bar interval: 1d, 1wk, 4h, 1h"),
    threshold: int = typer.Option(65, help="Confluence marker threshold"),
    output: Path | None = typer.Option(None, help="HTML output path"),
) -> None:
    """Render an interactive candlestick chart with Gann and planetary overlays."""
    start_date = _parse_date(start)
    end_date = _parse_date(end) if end else date.today()
    df, pivots, events = scan_symbol(symbol, start_date, end_date, interval=interval)
    fig = build_chart(symbol, df, pivots=pivots, events=events, score_threshold=threshold)
    path = output or Path(f"reports/{symbol.replace('/', '_')}_{interval}_gann_chart.html")
    write_chart(fig, path)
    console.print(f"Wrote {path}")
    console.print(f"Bars: {len(df)}  pivots: {len(pivots)}  scored days: {len(events)}")


@app.command()
def backtest(
    symbol: str = typer.Option("SPY", help="Symbol"),
    years: int = typer.Option(10, help="Lookback years"),
    threshold: int = typer.Option(65, help="Confluence score threshold"),
) -> None:
    """Run a historical volatility and turning-point event study."""
    cfg = load_config()
    end = date.today()
    start = date(end.year - years, end.month, end.day)
    df = load_ohlcv(symbol, start=start, end=end)
    pivots = detect_pivots(df)
    table = longitude_table(start, end)
    aspect_cfg = cfg.get("aspects", {})
    aspects = detect_aspects(
        start,
        end,
        inner_orb=float(aspect_cfg.get("inner_orb_deg", 1.0)),
        outer_orb=float(aspect_cfg.get("outer_orb_deg", 0.5)),
        table=table,
    )
    cycles = detect_cycle_events(table=table)
    events = score_range(symbol, df, pivots, start, end, aspects, cycles, table)
    report = run_event_study(symbol, df, events, pivots, threshold=threshold)

    out = Table(title=f"Event study {symbol}  threshold={threshold}")
    out.add_column("Horizon")
    out.add_column("N events")
    out.add_column("Event |r|")
    out.add_column("Baseline |r|")
    out.add_column("MW p")
    out.add_column("Boot p")
    out.add_column("Effect")
    out.add_column("Rev event")
    out.add_column("Rev base")
    for row in report.horizons:
        out.add_row(
            str(row.horizon),
            str(row.n_events),
            f"{row.event_mean_vol:.5f}",
            f"{row.baseline_mean_vol:.5f}",
            f"{row.mannwhitney_p:.4f}",
            f"{row.bootstrap_p:.4f}",
            f"{row.effect_size:.3f}",
            f"{row.event_reversal_rate:.3f}",
            f"{row.baseline_reversal_rate:.3f}",
        )
    console.print(out)
    console.print(
        "Interpretation: p-values are reported as-is. A high confluence score is a volatility window, not a guaranteed reversal."
    )


if __name__ == "__main__":
    app()
