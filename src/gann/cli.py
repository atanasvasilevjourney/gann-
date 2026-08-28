"""Command-line interface for celestial Gann moon analysis."""

from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path

from gann.celestial import get_celestial_snapshot
from gann.chart import plot_moon_chart
from gann.correlation import analyze, format_report
from gann.eclipses import get_eclipse_events, get_next_eclipse
from gann.gann import compute_gann_angles, square_of_nine_levels
from gann.market import fetch_ohlcv
from gann.moon import get_moon_events, get_moon_snapshot
from gann.swings import detect_swings


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def cmd_moon(args: argparse.Namespace) -> None:
    if args.start and args.end:
        events = get_moon_events(_parse_date(args.start), _parse_date(args.end))
        for event in events:
            print(f"{event.date}  {event.symbol}  {event.label}  ({event.illumination:.0%} lit)")
    else:
        snap = get_moon_snapshot(date.today())
        print(f"Today ({snap.date}): {snap.symbol} {snap.label} — {snap.illumination:.0%} illuminated")
        print(f"Nearest major phase: {snap.nearest_major.value} in {snap.days_to_nearest_major:.1f} days")


def cmd_celestial(args: argparse.Namespace) -> None:
    target = _parse_date(args.date) if args.date else date.today()
    snapshot = get_celestial_snapshot(target)
    print(f"=== Celestial Snapshot: {snapshot['date']} ===\n")
    print("Planet Positions:")
    for p in snapshot["planets"]:
        print(f"  {p.name:8s}  {p.longitude:6.2f}°  {p.sign} {p.sign_degree}°")
    if snapshot["aspects"]:
        print("\nActive Aspects:")
        for a in snapshot["aspects"]:
            print(f"  {a.planet_a}-{a.planet_b}  {a.aspect.value}  ({a.angle}°, orb {a.orb}°)")


def cmd_eclipse(args: argparse.Namespace) -> None:
    if args.next:
        nxt = get_next_eclipse(major_only=args.major)
        if nxt:
            print(f"Next eclipse: {nxt.date}  {nxt.label}  (magnitude {nxt.magnitude})")
        else:
            print("No upcoming eclipse found.")
        return

    start = _parse_date(args.start) if args.start else date.today().replace(month=1, day=1)
    end = _parse_date(args.end) if args.end else date.today().replace(month=12, day=31)
    events = get_eclipse_events(start, end, major_only=args.major, include_partial=not args.major)
    for event in events:
        tag = "MAJOR" if event.is_major else "minor"
        print(f"{event.date}  [{tag}]  {event.label}  ({event.kind.value}, mag {event.magnitude})")


def cmd_analyze(args: argparse.Namespace) -> None:
    report = analyze(
        symbol=args.symbol,
        start=_parse_date(args.start) if args.start else None,
        end=_parse_date(args.end) if args.end else None,
        period=args.period,
        lookback=args.lookback,
        moon_tolerance=args.tolerance,
        eclipse_tolerance=args.eclipse_tolerance,
        gann_pivot=_parse_date(args.pivot) if args.pivot else None,
    )
    print(format_report(report))

    if args.chart:
        df = fetch_ohlcv(
            args.symbol,
            start=report.start,
            end=report.end,
        )
        swings = detect_swings(df, lookback=args.lookback)
        moon_events = get_moon_events(report.start, report.end)
        eclipse_events = get_eclipse_events(report.start, report.end)

        gann_lines = None
        if args.pivot and swings:
            pivot = _parse_date(args.pivot)
            pivot_price = float(df.loc[str(pivot), "Low"]) if str(pivot) in df.index.strftime("%Y-%m-%d") else float(df["Low"].iloc[0])
            gann_lines = compute_gann_angles(pivot, pivot_price, [idx.date() for idx in df.index])

        output = args.output or f"output/{args.symbol}_moon_analysis.png"
        plot_moon_chart(
            df,
            symbol=args.symbol,
            moon_events=moon_events,
            eclipse_events=eclipse_events,
            swings=swings,
            gann_lines=gann_lines,
            output=output,
        )
        print(f"\nChart saved to {output}")


def cmd_gann(args: argparse.Namespace) -> None:
    price = args.price
    levels = square_of_nine_levels(price, steps=args.steps)
    print(f"=== Square of Nine levels around {price:,.2f} ===\n")
    for level in levels:
        direction = "support" if level.price < price else "resistance"
        print(f"  {level.angle_degrees:+6.0f}°  {level.price:>12,.2f}  ({direction})")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Celestial astrology, Gann cycles, and lunar market analysis",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    moon_parser = sub.add_parser("moon", help="Show moon phases")
    moon_parser.add_argument("--start", help="Start date YYYY-MM-DD")
    moon_parser.add_argument("--end", help="End date YYYY-MM-DD")
    moon_parser.set_defaults(func=cmd_moon)

    celestial_parser = sub.add_parser("celestial", help="Show planetary positions and aspects")
    celestial_parser.add_argument("--date", help="Date YYYY-MM-DD (default: today)")
    celestial_parser.set_defaults(func=cmd_celestial)

    eclipse_parser = sub.add_parser("eclipse", help="Show solar and lunar eclipses")
    eclipse_parser.add_argument("--start", help="Start date YYYY-MM-DD")
    eclipse_parser.add_argument("--end", help="End date YYYY-MM-DD")
    eclipse_parser.add_argument("--next", action="store_true", help="Show next upcoming eclipse")
    eclipse_parser.add_argument("--major", action="store_true", help="Major eclipses only (total/annular)")
    eclipse_parser.set_defaults(func=cmd_eclipse)

    analyze_parser = sub.add_parser("analyze", help="Analyze symbol for moon/Gann correlations")
    analyze_parser.add_argument("symbol", help="Ticker symbol (e.g. NQ, AAPL, BTC)")
    analyze_parser.add_argument("--period", default="6mo", help="Data period (default: 6mo)")
    analyze_parser.add_argument("--start", help="Start date YYYY-MM-DD")
    analyze_parser.add_argument("--end", help="End date YYYY-MM-DD")
    analyze_parser.add_argument("--lookback", type=int, default=5, help="Swing detection lookback")
    analyze_parser.add_argument("--tolerance", type=int, default=2, help="Moon alignment tolerance in days")
    analyze_parser.add_argument("--eclipse-tolerance", type=int, default=3, help="Eclipse alignment tolerance in days")
    analyze_parser.add_argument("--pivot", help="Gann cycle pivot date YYYY-MM-DD")
    analyze_parser.add_argument("--chart", action="store_true", help="Generate chart PNG")
    analyze_parser.add_argument("--output", help="Chart output path")
    analyze_parser.set_defaults(func=cmd_analyze)

    gann_parser = sub.add_parser("gann", help="Square of Nine price levels")
    gann_parser.add_argument("price", type=float, help="Center price")
    gann_parser.add_argument("--steps", type=int, default=8, help="Number of levels each direction")
    gann_parser.set_defaults(func=cmd_gann)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
