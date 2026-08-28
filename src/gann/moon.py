"""Lunar phase calculations and moon event detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Iterator

import ephem


class MoonPhase(str, Enum):
    NEW = "new_moon"
    WAXING_CRESCENT = "waxing_crescent"
    FIRST_QUARTER = "first_quarter"
    WAXING_GIBBOUS = "waxing_gibbous"
    FULL = "full_moon"
    WANING_GIBBOUS = "waning_gibbous"
    LAST_QUARTER = "last_quarter"
    WANING_CRESCENT = "waning_crescent"


MAJOR_PHASES = {MoonPhase.NEW, MoonPhase.FIRST_QUARTER, MoonPhase.FULL, MoonPhase.LAST_QUARTER}

PHASE_LABELS = {
    MoonPhase.NEW: "New Moon",
    MoonPhase.WAXING_CRESCENT: "Waxing Crescent",
    MoonPhase.FIRST_QUARTER: "First Quarter",
    MoonPhase.WAXING_GIBBOUS: "Waxing Gibbous",
    MoonPhase.FULL: "Full Moon",
    MoonPhase.WANING_GIBBOUS: "Waning Gibbous",
    MoonPhase.LAST_QUARTER: "Last Quarter",
    MoonPhase.WANING_CRESCENT: "Waning Crescent",
}

PHASE_SYMBOLS = {
    MoonPhase.NEW: "🌑",
    MoonPhase.WAXING_CRESCENT: "🌒",
    MoonPhase.FIRST_QUARTER: "🌓",
    MoonPhase.WAXING_GIBBOUS: "🌔",
    MoonPhase.FULL: "🌕",
    MoonPhase.WANING_GIBBOUS: "🌖",
    MoonPhase.LAST_QUARTER: "🌗",
    MoonPhase.WANING_CRESCENT: "🌘",
}


@dataclass(frozen=True)
class MoonEvent:
    date: date
    phase: MoonPhase
    illumination: float
    label: str
    symbol: str


@dataclass(frozen=True)
class MoonSnapshot:
    date: date
    phase: MoonPhase
    illumination: float
    label: str
    symbol: str
    days_since_new: float
    days_to_nearest_major: float
    nearest_major: MoonPhase


def _to_date(value: date | datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value


def _to_ephem(value: date | datetime) -> ephem.Date:
    if isinstance(value, datetime):
        return ephem.Date(value)
    return ephem.Date(datetime.combine(value, datetime.min.time()))


def moon_illumination(value: date | datetime) -> float:
    """Return moon illumination fraction (0.0 = new, 1.0 = full)."""
    moon = ephem.Moon(_to_ephem(value))
    return float(moon.phase) / 100.0


def classify_phase(illumination: float, waxing: bool) -> MoonPhase:
    """Map illumination and waxing/waning state to a named phase."""
    pct = illumination * 100
    if pct < 2:
        return MoonPhase.NEW
    if pct > 98:
        return MoonPhase.FULL

    if waxing:
        if pct < 45:
            return MoonPhase.WAXING_CRESCENT
        if pct < 55:
            return MoonPhase.FIRST_QUARTER
        return MoonPhase.WAXING_GIBBOUS

    if pct > 55:
        return MoonPhase.WANING_GIBBOUS
    if pct > 45:
        return MoonPhase.LAST_QUARTER
    return MoonPhase.WANING_CRESCENT


def get_moon_snapshot(value: date | datetime) -> MoonSnapshot:
    """Return detailed moon phase information for a given date."""
    dt = _to_ephem(value)
    moon = ephem.Moon(dt)
    prev_moon = ephem.Moon(dt - 1)
    illumination = float(moon.phase) / 100.0
    waxing = float(moon.phase) >= float(prev_moon.phase)
    phase = classify_phase(illumination, waxing)

    prev_new = ephem.previous_new_moon(dt)
    next_new = ephem.next_new_moon(dt)
    days_since_new = float(dt - prev_new)
    days_to_new = min(float(next_new - dt), days_since_new)

    prev_full = ephem.previous_full_moon(dt)
    next_full = ephem.next_full_moon(dt)
    days_to_full = min(float(next_full - dt), float(dt - prev_full))

    if days_to_new <= days_to_full:
        nearest_major = MoonPhase.NEW
        days_to_nearest = days_to_new
    else:
        nearest_major = MoonPhase.FULL
        days_to_nearest = days_to_full

    return MoonSnapshot(
        date=_to_date(value),
        phase=phase,
        illumination=illumination,
        label=PHASE_LABELS[phase],
        symbol=PHASE_SYMBOLS[phase],
        days_since_new=days_since_new,
        days_to_nearest_major=days_to_nearest,
        nearest_major=nearest_major,
    )


def _find_phase_event(start: date, finder, phase: MoonPhase) -> MoonEvent:
    dt = _to_ephem(start)
    event_dt = finder(dt)
    event_date = ephem.Date(event_dt).datetime().date()
    snap = get_moon_snapshot(event_date)
    return MoonEvent(
        date=event_date,
        phase=phase,
        illumination=snap.illumination,
        label=PHASE_LABELS[phase],
        symbol=PHASE_SYMBOLS[phase],
    )


def iter_moon_events(start: date, end: date) -> Iterator[MoonEvent]:
    """Yield major moon phase events (new, first quarter, full, last quarter) in range."""
    cursor = start
    while cursor <= end:
        dt = _to_ephem(cursor)
        next_new = ephem.next_new_moon(dt)
        next_first = ephem.next_first_quarter_moon(dt)
        next_full = ephem.next_full_moon(dt)
        next_last = ephem.next_last_quarter_moon(dt)

        candidates = [
            (next_new, MoonPhase.NEW),
            (next_first, MoonPhase.FIRST_QUARTER),
            (next_full, MoonPhase.FULL),
            (next_last, MoonPhase.LAST_QUARTER),
        ]
        event_dt, phase = min(candidates, key=lambda item: item[0])
        event_date = ephem.Date(event_dt).datetime().date()
        if event_date > end:
            break

        snap = get_moon_snapshot(event_date)
        yield MoonEvent(
            date=event_date,
            phase=phase,
            illumination=snap.illumination,
            label=PHASE_LABELS[phase],
            symbol=PHASE_SYMBOLS[phase],
        )
        cursor = event_date + timedelta(days=1)


def get_moon_events(start: date, end: date) -> list[MoonEvent]:
    """Return all major moon events between start and end (inclusive)."""
    return list(iter_moon_events(start, end))


def nearest_major_phase(value: date | datetime, tolerance_days: float = 2.0) -> MoonEvent | None:
    """Return the nearest major phase if within tolerance, else None."""
    snap = get_moon_snapshot(value)
    if snap.days_to_nearest_major > tolerance_days:
        return None
    return MoonEvent(
        date=snap.date,
        phase=snap.nearest_major,
        illumination=snap.illumination,
        label=PHASE_LABELS[snap.nearest_major],
        symbol=PHASE_SYMBOLS[snap.nearest_major],
    )
