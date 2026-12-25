"""Typer CLI for scanning, levels, and event studies."""

from __future__ import annotations

from datetime import date, datetime, timedelta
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
from gann_astro_engine.alerts import DEFAULT_SYMBOLS, build_alerts, write_alerts
from gann_astro_engine.astro.ascendant import project_ascendant_milestones
from gann_astro_engine.astro.degree_price import planetary_degree_levels
from gann_astro_engine.gann.ellipse import build_ellipse, convert_bars
from gann_astro_engine.astro.aspects import detect_aspects
from gann_astro_engine.astro.cycles import detect_cycle_events
from gann_astro_engine.astro.ephemeris import longitude_table
from gann_astro_engine.astro.vibration import find_vibration_repeats
from gann_astro_engine.gann.geometry_time import bars_between, map_projections_to_bars, measure_swing
from gann_astro_engine.stats.planet_signs import current_planet_sign, planet_sign_returns
from gann_astro_engine.stats.weekday import weekday_statistics
from gann_astro_engine.technical.calendar_pivots import calendar_pivots
from gann_astro_engine.technical.trend import snapshot_trend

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
    method: str = typer.Option("confluence", help="confluence, conjunction, or moon-mars"),
) -> None:
    """Run a historical volatility and turning-point event study."""
    from gann_astro_engine.astro.timing import conjunction_clusters, moon_mars_oppositions
    from gann_astro_engine.backtest.event_study import run_event_study_on_dates

    end = date.today()
    start = date(end.year - years, end.month, end.day)
    df = load_ohlcv(symbol, start=start, end=end)
    pivots = detect_pivots(df)

    if method == "conjunction":
        dates = [event.date for event in conjunction_clusters(start, end, orb=1.0, min_cluster=2)]
        report = run_event_study_on_dates(symbol, df, dates, pivots)
        title = f"Event study {symbol}  method=conjunction"
    elif method == "moon-mars":
        dates = [event.date for event in moon_mars_oppositions(start, end, orb=2.0)]
        report = run_event_study_on_dates(symbol, df, dates, pivots)
        title = f"Event study {symbol}  method=moon-mars"
    elif method == "confluence":
        cfg = load_config()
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
        title = f"Event study {symbol}  threshold={threshold}"
    else:
        raise typer.BadParameter("method must be confluence, conjunction, or moon-mars")

    out = Table(title=title)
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


@app.command()
def geometry(
    delta_bars: float | None = typer.Option(None, help="Swing duration in candles"),
    delta_price: float | None = typer.Option(None, help="Absolute swing price move"),
    time_unit: float = typer.Option(20.0, help="Reference time unit in candles"),
    price_unit: float = typer.Option(100.0, help="Reference price unit in points"),
    multiples: int = typer.Option(4, help="Number of forward multiples"),
    symbol: str | None = typer.Option(None, help="Optional symbol to map windows onto bars"),
    interval: str = typer.Option("4h", help="Bar interval when mapping to a chart"),
    anchor: str | None = typer.Option(None, help="Swing start timestamp YYYY-MM-DD or YYYY-MM-DDTHH:MM"),
    swing_end: str | None = typer.Option(None, help="Swing end timestamp, used to count candles"),
) -> None:
    """Project geometric time windows from a completed swing. Windows are not trade signals."""
    df = None
    if symbol and anchor and swing_end and (delta_bars is None or delta_price is None):
        start = datetime.fromisoformat(anchor).date()
        end = datetime.fromisoformat(swing_end).date()
        df = load_ohlcv(symbol, start=start, end=end + timedelta(days=2), interval=interval)
        if delta_bars is None:
            delta_bars = float(bars_between(df, anchor, swing_end))
        if delta_price is None:
            raise typer.BadParameter("Provide --delta-price, or pass both swing prices via a later enhancement.")

    if delta_bars is None or delta_price is None:
        raise typer.BadParameter("Provide --delta-bars and --delta-price.")

    swing = measure_swing(delta_bars, delta_price, time_unit=time_unit, price_unit=price_unit, multiples=multiples)
    if symbol and anchor:
        if df is None:
            start = datetime.fromisoformat(anchor).date()
            df = load_ohlcv(symbol, start=start, end=date.today(), interval=interval)
        swing = map_projections_to_bars(swing, df, anchor)

    console.print(
        f"ΔT={swing.delta_bars:.2f}  ΔP={swing.delta_price:.4f}  "
        f"Tn={swing.normalized_time:.4f}  Pn={swing.normalized_price:.6f}"
    )
    console.print(
        f"Distance C={swing.distance:.6f}  angle={swing.angle_deg:.2f}°  "
        f"primary={swing.primary_candles:.2f} candles"
    )
    table = Table(title="Geometric time windows — attention points, not entries")
    table.add_column("Multiple")
    table.add_column("Candles")
    table.add_column("Rounded")
    table.add_column("Chart time")
    for item in swing.projections:
        stamp = item.timestamp.isoformat(sep=" ") if item.timestamp else "beyond loaded bars"
        table.add_row(str(item.multiple), f"{item.candles:.2f}", str(item.rounded_candles), stamp)
    console.print(table)
    console.print("A projected window marks when to watch price. Direction still requires confirmation.")


@app.command()
def vibration(
    body_a: str = typer.Option("Mercury", help="First body"),
    body_b: str = typer.Option("Pluto", help="Second body"),
    anchor: str = typer.Option(..., help="Swing date YYYY-MM-DD"),
    end: str | None = typer.Option(None, help="Search end YYYY-MM-DD"),
    frame: str = typer.Option("heliocentric", help="heliocentric or geocentric"),
    orb: float = typer.Option(0.5, help="Repeat orb in degrees"),
) -> None:
    """Find later dates when a swing's planetary separation repeats."""
    anchor_date = _parse_date(anchor)
    end_date = _parse_date(end) if end else date(anchor_date.year + 1, anchor_date.month, anchor_date.day)
    target, hits = find_vibration_repeats(
        body_a, body_b, anchor_date, end=end_date, frame=frame, orb=orb
    )
    console.print(f"{frame} {body_a}-{body_b} separation at {anchor_date}: {target:.2f}°")
    table = Table(title="Planetary vibration repeats")
    table.add_column("Date")
    table.add_column("Separation")
    table.add_column("Orb")
    for hit in hits:
        table.add_row(hit.date.isoformat(), f"{hit.separation:.2f}°", f"{hit.orb:.2f}°")
    console.print(table)
    console.print("A repeated angle is a time window. Wait for price confirmation.")


@app.command()
def ascendant(
    when: str = typer.Option(..., help="Reference timestamp YYYY-MM-DDTHH:MM in UTC"),
    latitude: float = typer.Option(..., help="Geographic latitude"),
    longitude: float = typer.Option(..., help="Geographic longitude, east positive"),
) -> None:
    """Project 0/45/90/180/270/360° ascendant milestones from a reference time."""
    reference = datetime.fromisoformat(when)
    marks = project_ascendant_milestones(reference, latitude, longitude)
    table = Table(title="Ascendant milestones")
    table.add_column("Degrees")
    table.add_column("UTC time")
    table.add_column("Ascendant")
    for mark in marks:
        table.add_row(f"{mark.degrees_from_reference:.0f}°", mark.timestamp.isoformat(), f"{mark.ascendant:.2f}°")
    console.print(table)
    console.print("Ascendant times are observation windows. They do not dictate direction.")


@app.command()
def ellipse(
    major: float = typer.Option(..., help="Major diameter in bars"),
    minor: float = typer.Option(..., help="Minor diameter in bars"),
    source_minutes: int = typer.Option(240, help="Source bar length in minutes"),
    target_minutes: int = typer.Option(15, help="Target bar length for conversion"),
) -> None:
    """Project 90/180/270/360° ellipse arc-length windows. Not trade signals."""
    model = build_ellipse(major, minor)
    console.print(
        f"a={model.semi_major:.2f}  b={model.semi_minor:.2f}  "
        f"c={model.focus:.4f}  e={model.eccentricity:.4f}"
    )
    table = Table(title="Ellipse time windows")
    table.add_column("Angle")
    table.add_column("Arc bars")
    table.add_column("Rounded")
    table.add_column(f"{target_minutes}m bars")
    for item in model.projections:
        converted = convert_bars(item.rounded_bars, source_minutes, target_minutes)
        table.add_row(
            f"{item.angle_deg:.0f}°",
            f"{item.arc_bars:.4f}",
            str(item.rounded_bars),
            f"{converted:.0f}",
        )
    console.print(table)
    console.print("These windows mark when to watch price. Direction needs confirmation.")


@app.command("degree-price")
def degree_price(
    reference: float = typer.Option(..., help="Reference swing price"),
    when: str | None = typer.Option(None, help="Date YYYY-MM-DD"),
    frame: str = typer.Option("geocentric", help="geocentric or heliocentric"),
    modulus: float | None = typer.Option(None, help="Price block size; default scales with the reference"),
    mode: str = typer.Option("block", help="block, harmonic, or points"),
    points_per_degree: float = typer.Option(1.0, help="Scale used by --mode points"),
) -> None:
    """Map planetary degrees onto price levels around a reference swing."""
    day = _parse_date(when) if when else date.today()
    levels = planetary_degree_levels(
        day,
        reference,
        frame=frame,
        modulus=modulus,
        mode=mode,
        points_per_degree=points_per_degree,
    )
    table = Table(title=f"Degree-price levels {day}  ref {reference}")
    table.add_column("Body")
    table.add_column("Longitude")
    table.add_column("Price")
    for level in levels:
        table.add_row(level.body, f"{level.longitude:.2f}°", f"{level.price:.4f}")
    console.print(table)


@app.command()
def calibrate(
    price: float = typer.Option(..., help="Observed price level"),
    longitude: float = typer.Option(..., help="Planetary longitude in degrees"),
) -> None:
    """Show candidate points-per-degree scales for an observed price and longitude."""
    from gann_astro_engine.astro.degree_price import calibrate_points_per_degree

    rows = calibrate_points_per_degree(price, longitude)
    table = Table(title="Degree-price scale candidates")
    table.add_column("Harmonic k")
    table.add_column("Points / degree")
    table.add_column("Reconstructed")
    for row in rows:
        table.add_row(str(row["harmonic"]), f"{row['points_per_degree']:.4f}", f"{row['reconstructed_price']:.4f}")
    console.print(table)
    console.print("A candidate scale is a hypothesis. Check it on later dates before using it.")


@app.command()
def alerts(
    symbols: str = typer.Option(",".join(DEFAULT_SYMBOLS), help="Comma-separated symbols"),
    interval: str = typer.Option("15m", help="Intraday interval"),
    horizon_days: int = typer.Option(3, help="Days ahead for conjunction and Moon-Mars windows"),
    output: Path = typer.Option(Path("reports/alerts.json"), help="Alert JSON path"),
) -> None:
    """Scan indices, gold, and FX for upcoming timing windows and level touches."""
    chosen = tuple(item.strip() for item in symbols.split(",") if item.strip())
    found = build_alerts(symbols=chosen, interval=interval, horizon_days=horizon_days)
    path = write_alerts(found, output)
    table = Table(title="Timing alerts — watch windows, not entries")
    table.add_column("When")
    table.add_column("Symbol")
    table.add_column("Kind")
    table.add_column("Detail")
    for item in found[:40]:
        table.add_row(item.when, item.symbol, item.kind, item.message)
    console.print(table)
    console.print(f"Wrote {path}")
    console.print("Educational only. A window is not a trade until price confirms.")


@app.command()
def technical(
    symbol: str = typer.Option("SPY", help="Symbol"),
    interval: str = typer.Option("1d", help="Bar interval"),
    lookback_days: int = typer.Option(500, help="History window"),
) -> None:
    """Show SMA slope count, MACD cross, and 200-day regime."""
    end = date.today()
    start = end - timedelta(days=lookback_days)
    df = load_ohlcv(symbol, start=start, end=end, interval=interval)
    snap = snapshot_trend(df)
    console.print(
        f"{symbol} close {snap.close:.4f}  regime {snap.regime}  "
        f"MAs up {snap.slopes_up}/6  down {snap.slopes_down}/6"
    )
    console.print(
        f"MACD {snap.macd:.4f}  signal {snap.macd_signal:.4f}  "
        f"hist {snap.macd_hist:.4f}  cross {snap.macd_cross}"
    )
    console.print(
        "Above SMA200" if snap.above_sma200 else "At or below SMA200",
        "— technical context only, not a trade signal.",
    )


@app.command()
def pivots(
    symbol: str = typer.Option("SPY", help="Symbol"),
    as_of: str | None = typer.Option(None, help="Date YYYY-MM-DD"),
) -> None:
    """Show daily through yearly floor pivots, including half-year levels."""
    day = _parse_date(as_of) if as_of else date.today()
    df = load_ohlcv(symbol, start=date(day.year - 2, 1, 1), end=day, interval="1d")
    levels = calendar_pivots(df, as_of=day)
    table = Table(title=f"{symbol} calendar pivots as of {day}")
    table.add_column("Period")
    table.add_column("S2")
    table.add_column("S1")
    table.add_column("Pivot")
    table.add_column("R1")
    table.add_column("R2")
    for item in levels:
        table.add_row(
            item.period,
            f"{item.s2:.2f}",
            f"{item.s1:.2f}",
            f"{item.pivot:.2f}",
            f"{item.r1:.2f}",
            f"{item.r2:.2f}",
        )
    console.print(table)
    console.print("Pivot levels stay fixed for the period. A touch is not a reversal by itself.")


@app.command()
def weekdays(
    symbol: str = typer.Option("SPY", help="Symbol"),
    years: int = typer.Option(1, help="Lookback years"),
) -> None:
    """Show weekday returns and a last-10 strength score."""
    end = date.today()
    start = date(end.year - years, end.month, end.day)
    df = load_ohlcv(symbol, start=start, end=end)
    table = Table(title=f"{symbol} weekday statistics")
    table.add_column("Day")
    table.add_column("N")
    table.add_column("Avg")
    table.add_column("Up %")
    table.add_column("Strength")
    table.add_column("Last 10")
    for row in weekday_statistics(df):
        table.add_row(
            row.weekday,
            str(row.count),
            f"{row.average_return:.4%}",
            f"{row.frequency_up:.1%}",
            f"{row.strength:.4%}",
            f"{row.last_n_strength:.4%}",
        )
    console.print(table)


@app.command("planet-signs")
def planet_signs(
    symbol: str = typer.Option("SPY", help="Symbol"),
    planet: str = typer.Option("Mars", help="Planet name"),
    regime: str = typer.Option("bull", help="bull, bear, or all"),
    years: int = typer.Option(10, help="Lookback years"),
) -> None:
    """Average daily return by geocentric sign, optionally split by the 200-day regime."""
    end = date.today()
    start = date(end.year - years, end.month, end.day)
    df = load_ohlcv(symbol, start=start, end=end)
    table = Table(title=f"{symbol} {planet} sign returns  regime={regime}")
    table.add_column("Sign")
    table.add_column("N")
    table.add_column("Avg return")
    for row in planet_sign_returns(df, planet=planet, regime=regime):
        table.add_row(row.sign, str(row.count), f"{row.average_return:.4%}")
    console.print(table)
    console.print(f"Current {planet} sign: {current_planet_sign(planet, end)}")
    console.print("Sign averages are historical descriptions, not forecasts.")


@app.command("swing-backtest")
def swing_backtest(
    symbols: str = typer.Option(
        "GOLD,US100,SPY,BTC/USDT",
        help="Comma-separated symbols (GOLD=GC=F, US100=^NDX)",
    ),
    years: int = typer.Option(5, help="Lookback years of daily history"),
    grade: str = typer.Option("A+", help="Signal grade: A+, A, B, or unconfirmed_high"),
    reports_dir: Path = typer.Option(Path("reports"), help="Output directory"),
) -> None:
    """Walk-forward swing backtest with realistic risk, costs, and saved report."""
    from gann_astro_engine.backtest.report import metrics_row_table, pnl_summary_table, write_report
    from gann_astro_engine.backtest.signals import SignalGrade
    from gann_astro_engine.backtest.swing_backtest import DEFAULT_SWING_SYMBOLS, run_multi_market_backtest

    grade_map = {
        "A+": SignalGrade.A_PLUS,
        "A": SignalGrade.A,
        "B": SignalGrade.B,
        "unconfirmed_high": SignalGrade.UNCONFIRMED_HIGH,
    }
    if grade not in grade_map:
        raise typer.BadParameter("grade must be A+, A, B, or unconfirmed_high")

    end = date.today()
    start = date(end.year - years, end.month, end.day)
    chosen = [s.strip() for s in symbols.split(",") if s.strip()] or list(DEFAULT_SWING_SYMBOLS)

    console.print(
        f"[bold]Swing backtest[/bold] {start} → {end}  grade={grade}  symbols={', '.join(chosen)}"
    )
    payload = run_multi_market_backtest(
        chosen,
        start,
        end,
        grade=grade_map[grade],
    )
    json_path, md_path = write_report(payload, reports_dir)
    console.print(pnl_summary_table(payload["scenarios"]))
    console.print("")
    console.print(metrics_row_table(payload["scenarios"]))
    console.print(f"\nWrote [cyan]{json_path}[/cyan] and [cyan]{md_path}[/cyan]")
    console.print(
        "Non-repainting walk-forward scoring; results are hypothetical and not investment advice."
    )


@app.command()
def terminal(
    host: str = typer.Option("127.0.0.1", help="Bind address"),
    port: int = typer.Option(8766, help="Port"),
) -> None:
    """Open the local astro trading terminal."""
    from gann_astro_engine.terminal.server import serve

    serve(host=host, port=port)


if __name__ == "__main__":
    app()
