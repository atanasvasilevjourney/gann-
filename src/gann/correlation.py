"""Correlate lunar phases and celestial events with market turning points."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from gann.celestial import CelestialAspect, detect_aspects, get_planet_positions
from gann.eclipses import EclipseEvent, get_eclipse_events
from gann.gann import GannTimeCycle, compute_time_cycles, find_cycle_hits
from gann.market import fetch_ohlcv
from gann.moon import MoonEvent, MoonPhase, get_moon_events, get_moon_snapshot
from gann.swings import SwingPoint, detect_swings


@dataclass(frozen=True)
class MoonSwingAlignment:
    swing: SwingPoint
    moon_event: MoonEvent
    days_apart: int
    interpretation: str


@dataclass(frozen=True)
class EclipseSwingAlignment:
    swing: SwingPoint
    eclipse: EclipseEvent
    days_apart: int
    interpretation: str


@dataclass(frozen=True)
class CorrelationReport:
    symbol: str
    start: date
    end: date
    total_swings: int
    moon_alignments: list[MoonSwingAlignment]
    eclipse_alignments: list[EclipseSwingAlignment]
    gann_hits: list[tuple]
    celestial_aspects_at_swings: list[tuple[SwingPoint, list[CelestialAspect]]]
    stats: dict


INTERPRETATIONS = {
    (MoonPhase.FULL, "low"): "Full Moon at swing LOW — classic reversal buy signal in lunar trading",
    (MoonPhase.NEW, "high"): "New Moon at swing HIGH — classic reversal sell signal in lunar trading",
    (MoonPhase.FULL, "high"): "Full Moon at swing HIGH — potential exhaustion top",
    (MoonPhase.NEW, "low"): "New Moon at swing LOW — potential capitulation bottom",
    (MoonPhase.FIRST_QUARTER, "high"): "First Quarter at swing HIGH — decision point resistance",
    (MoonPhase.FIRST_QUARTER, "low"): "First Quarter at swing LOW — decision point support",
    (MoonPhase.LAST_QUARTER, "high"): "Last Quarter at swing HIGH — distribution phase top",
    (MoonPhase.LAST_QUARTER, "low"): "Last Quarter at swing LOW — accumulation phase bottom",
}


def _interpret(phase: MoonPhase, swing_kind: str) -> str:
    return INTERPRETATIONS.get(
        (phase, swing_kind),
        f"{phase.value.replace('_', ' ').title()} near swing {swing_kind.upper()}",
    )


def find_moon_swing_alignments(
    swings: list[SwingPoint],
    moon_events: list[MoonEvent],
    tolerance_days: int = 2,
) -> list[MoonSwingAlignment]:
    """Find swing points that align with moon phase events within tolerance."""
    alignments: list[MoonSwingAlignment] = []

    for swing in swings:
        for event in moon_events:
            days_apart = abs((swing.date - event.date).days)
            if days_apart <= tolerance_days:
                alignments.append(
                    MoonSwingAlignment(
                        swing=swing,
                        moon_event=event,
                        days_apart=days_apart,
                        interpretation=_interpret(event.phase, swing.kind),
                    )
                )

    return sorted(alignments, key=lambda a: a.swing.date)


ECLIPSE_INTERPRETATIONS = {
    ("solar", "total", "low"): "Major Solar Eclipse at swing LOW — powerful reversal signal in Gann astrology",
    ("solar", "total", "high"): "Major Solar Eclipse at swing HIGH — trend exhaustion / major top signal",
    ("solar", "annular", "low"): "Annular Solar Eclipse at swing LOW — significant turning point",
    ("solar", "annular", "high"): "Annular Solar Eclipse at swing HIGH — distribution warning",
    ("lunar", "total", "low"): "Major Lunar Eclipse at swing LOW — emotional capitulation bottom",
    ("lunar", "total", "high"): "Major Lunar Eclipse at swing HIGH — climax top before reversal",
}


def _interpret_eclipse(eclipse: EclipseEvent, swing_kind: str) -> str:
    key = (eclipse.kind.value, eclipse.eclipse_type.value, swing_kind)
    return ECLIPSE_INTERPRETATIONS.get(
        key,
        f"{eclipse.label} near swing {swing_kind.upper()}",
    )


def find_eclipse_swing_alignments(
    swings: list[SwingPoint],
    eclipses: list[EclipseEvent],
    tolerance_days: int = 3,
) -> list[EclipseSwingAlignment]:
    """Find swing points that align with eclipse dates within tolerance."""
    alignments: list[EclipseSwingAlignment] = []

    for swing in swings:
        for eclipse in eclipses:
            days_apart = abs((swing.date - eclipse.date).days)
            if days_apart <= tolerance_days:
                alignments.append(
                    EclipseSwingAlignment(
                        swing=swing,
                        eclipse=eclipse,
                        days_apart=days_apart,
                        interpretation=_interpret_eclipse(eclipse, swing.kind),
                    )
                )

    return sorted(alignments, key=lambda a: a.swing.date)


def compute_eclipse_correlation_stats(
    swings: list[SwingPoint],
    alignments: list[EclipseSwingAlignment],
) -> dict:
    """Compute statistics on eclipse-swing correlations."""
    highs = [s for s in swings if s.kind == "high"]
    lows = [s for s in swings if s.kind == "low"]

    def _pct(matched: list, total: list) -> float:
        return round(len(matched) / len(total) * 100, 1) if total else 0.0

    solar_at_low = [a for a in alignments if a.eclipse.kind.value == "solar" and a.swing.kind == "low"]
    solar_at_high = [a for a in alignments if a.eclipse.kind.value == "solar" and a.swing.kind == "high"]
    major_at_low = [a for a in alignments if a.eclipse.is_major and a.swing.kind == "low"]
    major_at_high = [a for a in alignments if a.eclipse.is_major and a.swing.kind == "high"]

    return {
        "total_eclipse_alignments": len(alignments),
        "solar_eclipse_at_low_pct": _pct(solar_at_low, lows),
        "solar_eclipse_at_high_pct": _pct(solar_at_high, highs),
        "major_eclipse_at_low_pct": _pct(major_at_low, lows),
        "major_eclipse_at_high_pct": _pct(major_at_high, highs),
    }


def compute_moon_correlation_stats(
    swings: list[SwingPoint],
    alignments: list[MoonSwingAlignment],
) -> dict:
    """Compute statistics on moon-swing correlations."""
    highs = [s for s in swings if s.kind == "high"]
    lows = [s for s in swings if s.kind == "low"]

    def _pct(matched: list, total: list) -> float:
        return round(len(matched) / len(total) * 100, 1) if total else 0.0

    full_at_low = [a for a in alignments if a.moon_event.phase == MoonPhase.FULL and a.swing.kind == "low"]
    new_at_high = [a for a in alignments if a.moon_event.phase == MoonPhase.NEW and a.swing.kind == "high"]
    full_at_high = [a for a in alignments if a.moon_event.phase == MoonPhase.FULL and a.swing.kind == "high"]
    new_at_low = [a for a in alignments if a.moon_event.phase == MoonPhase.NEW and a.swing.kind == "low"]

    return {
        "total_swings": len(swings),
        "swing_highs": len(highs),
        "swing_lows": len(lows),
        "total_moon_alignments": len(alignments),
        "full_moon_at_low_pct": _pct(full_at_low, lows),
        "new_moon_at_high_pct": _pct(new_at_high, highs),
        "full_moon_at_high_pct": _pct(full_at_high, highs),
        "new_moon_at_low_pct": _pct(new_at_low, lows),
        "alignment_rate_pct": _pct(alignments, swings),
    }


def analyze(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    period: str = "6mo",
    lookback: int = 5,
    moon_tolerance: int = 2,
    eclipse_tolerance: int = 3,
    gann_pivot: date | None = None,
) -> CorrelationReport:
    """
    Run full celestial + Gann + moon correlation analysis on a symbol.

    Returns a report with moon-swing alignments, Gann cycle hits, and stats.
    """
    df = fetch_ohlcv(symbol, start=start, end=end, period=period if not start else None)
    start_date = df.index[0].date()
    end_date = df.index[-1].date()

    swings = detect_swings(df, lookback=lookback)
    moon_events = get_moon_events(start_date, end_date)
    eclipse_events = get_eclipse_events(start_date, end_date)
    alignments = find_moon_swing_alignments(swings, moon_events, tolerance_days=moon_tolerance)
    eclipse_alignments = find_eclipse_swing_alignments(
        swings, eclipse_events, tolerance_days=eclipse_tolerance
    )

    gann_hits: list[tuple] = []
    if gann_pivot or swings:
        pivot = gann_pivot or swings[0].date
        cycles = compute_time_cycles(pivot)
        swing_dates = [s.date for s in swings]
        gann_hits = find_cycle_hits(cycles, swing_dates, tolerance_days=moon_tolerance)

    aspect_hits: list[tuple[SwingPoint, list[CelestialAspect]]] = []
    for swing in swings:
        positions = get_planet_positions(swing.date)
        aspects = detect_aspects(positions)
        tight = [a for a in aspects if a.orb <= 2]
        if tight:
            aspect_hits.append((swing, tight))

    stats = compute_moon_correlation_stats(swings, alignments)
    stats.update(compute_eclipse_correlation_stats(swings, eclipse_alignments))

    return CorrelationReport(
        symbol=symbol,
        start=start_date,
        end=end_date,
        total_swings=len(swings),
        moon_alignments=alignments,
        eclipse_alignments=eclipse_alignments,
        gann_hits=gann_hits,
        celestial_aspects_at_swings=aspect_hits,
        stats=stats,
    )


def format_report(report: CorrelationReport) -> str:
    """Format a correlation report as human-readable text."""
    lines = [
        f"=== Celestial Market Analysis: {report.symbol} ===",
        f"Period: {report.start} → {report.end}",
        f"Swing points detected: {report.total_swings}",
        "",
        "--- Moon Correlation Stats ---",
        f"  Full Moon at swing lows:  {report.stats['full_moon_at_low_pct']}% of lows",
        f"  New Moon at swing highs:  {report.stats['new_moon_at_high_pct']}% of highs",
        f"  Overall alignment rate:   {report.stats['alignment_rate_pct']}% of swings",
        "",
        "--- Eclipse Correlation Stats ---",
        f"  Solar eclipse at swing lows:  {report.stats.get('solar_eclipse_at_low_pct', 0)}% of lows",
        f"  Solar eclipse at swing highs: {report.stats.get('solar_eclipse_at_high_pct', 0)}% of highs",
        f"  Major eclipse at swing lows:  {report.stats.get('major_eclipse_at_low_pct', 0)}% of lows",
        "",
        "--- Moon-Swing Alignments ---",
    ]

    if not report.moon_alignments:
        lines.append("  No alignments found within tolerance.")
    else:
        for a in report.moon_alignments:
            lines.append(
                f"  {a.swing.date}  {a.swing.kind.upper():4s} @ {a.swing.price:,.2f}  "
                f"{a.moon_event.symbol} {a.moon_event.label} (±{a.days_apart}d)  — {a.interpretation}"
            )

    lines.extend(["", "--- Eclipse-Swing Alignments ---"])
    if not report.eclipse_alignments:
        lines.append("  No eclipse alignments found within tolerance.")
    else:
        for a in report.eclipse_alignments:
            lines.append(
                f"  {a.swing.date}  {a.swing.kind.upper():4s} @ {a.swing.price:,.2f}  "
                f"{a.eclipse.label} (±{a.days_apart}d)  — {a.interpretation}"
            )

    if report.gann_hits:
        lines.extend(["", "--- Gann Time Cycle Hits ---"])
        for cycle, hit_date in report.gann_hits[:10]:
            lines.append(
                f"  {hit_date}  ← {cycle.cycle_days}d cycle from pivot {cycle.pivot_date}"
            )

    if report.celestial_aspects_at_swings:
        lines.extend(["", "--- Tight Celestial Aspects at Swings ---"])
        for swing, aspects in report.celestial_aspects_at_swings[:10]:
            aspect_str = ", ".join(f"{a.planet_a}-{a.planet_b} {a.aspect.value}" for a in aspects)
            lines.append(f"  {swing.date}  {swing.kind.upper()} @ {swing.price:,.2f}  →  {aspect_str}")

    return "\n".join(lines)
