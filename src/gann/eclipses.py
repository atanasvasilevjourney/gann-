"""Solar and lunar eclipse detection for celestial market analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Iterator

import ephem


class EclipseKind(str, Enum):
    SOLAR = "solar"
    LUNAR = "lunar"


class EclipseType(str, Enum):
    TOTAL = "total"
    ANNULAR = "annular"
    PARTIAL = "partial"
    PENUMBRAL = "penumbral"
    HYBRID = "hybrid"


# NASA Five Millennium catalog — major eclipses commonly used in financial astrology.
# Dates are maximum eclipse (UTC calendar date).
KNOWN_ECLIPSES: dict[date, tuple[EclipseKind, EclipseType, str]] = {
    date(2020, 6, 21): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2020, 12, 14): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2021, 6, 10): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2021, 11, 19): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2021, 12, 4): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2022, 5, 16): (EclipseKind.LUNAR, EclipseType.TOTAL, "Major Lunar Eclipse"),
    date(2022, 10, 25): (EclipseKind.SOLAR, EclipseType.PARTIAL, "Partial Solar Eclipse"),
    date(2022, 11, 8): (EclipseKind.LUNAR, EclipseType.TOTAL, "Major Lunar Eclipse"),
    date(2023, 4, 20): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2023, 5, 5): (EclipseKind.LUNAR, EclipseType.PENUMBRAL, "Penumbral Lunar Eclipse"),
    date(2023, 10, 14): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2023, 10, 28): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2024, 3, 25): (EclipseKind.LUNAR, EclipseType.PENUMBRAL, "Penumbral Lunar Eclipse"),
    date(2024, 4, 8): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2024, 9, 18): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2024, 10, 2): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2025, 3, 14): (EclipseKind.LUNAR, EclipseType.TOTAL, "Major Lunar Eclipse"),
    date(2025, 3, 29): (EclipseKind.SOLAR, EclipseType.PARTIAL, "Partial Solar Eclipse"),
    date(2025, 9, 7): (EclipseKind.LUNAR, EclipseType.TOTAL, "Major Lunar Eclipse"),
    date(2025, 9, 21): (EclipseKind.SOLAR, EclipseType.PARTIAL, "Partial Solar Eclipse"),
    date(2026, 2, 17): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2026, 3, 3): (EclipseKind.LUNAR, EclipseType.TOTAL, "Major Lunar Eclipse"),
    date(2026, 8, 12): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2026, 8, 28): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2027, 2, 6): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2027, 8, 2): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2027, 8, 17): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2028, 1, 12): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2028, 1, 26): (EclipseKind.SOLAR, EclipseType.ANNULAR, "Annular Solar Eclipse"),
    date(2028, 7, 6): (EclipseKind.LUNAR, EclipseType.PARTIAL, "Partial Lunar Eclipse"),
    date(2028, 7, 22): (EclipseKind.SOLAR, EclipseType.TOTAL, "Major Solar Eclipse"),
    date(2028, 12, 31): (EclipseKind.LUNAR, EclipseType.TOTAL, "Major Lunar Eclipse"),
}


ECLIPSE_SYMBOLS = {
    (EclipseKind.SOLAR, EclipseType.TOTAL): "☀️🌑",
    (EclipseKind.SOLAR, EclipseType.ANNULAR): "☀️🌘",
    (EclipseKind.SOLAR, EclipseType.PARTIAL): "🌒",
    (EclipseKind.SOLAR, EclipseType.HYBRID): "☀️🌑",
    (EclipseKind.LUNAR, EclipseType.TOTAL): "🌕🌑",
    (EclipseKind.LUNAR, EclipseType.PARTIAL): "🌗",
    (EclipseKind.LUNAR, EclipseType.PENUMBRAL): "🌕",
}


@dataclass(frozen=True)
class EclipseEvent:
    date: date
    kind: EclipseKind
    eclipse_type: EclipseType
    label: str
    symbol: str
    magnitude: float
    is_major: bool


def _to_date(value: date | datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value


def _to_ephem(value: date | datetime) -> ephem.Date:
    if isinstance(value, datetime):
        return ephem.Date(value)
    return ephem.Date(datetime.combine(value, datetime.min.time()))


def _arcsec_to_deg(arcsec: float) -> float:
    return arcsec / 3600.0


def _separation_arcsec(sun: ephem.Body, moon: ephem.Body) -> float:
    return float(ephem.separation(sun, moon)) * 180.0 / math.pi * 3600.0


def _solar_eclipse_magnitude(separation_arcsec: float, sun_diam: float, moon_diam: float) -> float:
    sun_r = sun_diam / 2.0
    moon_r = moon_diam / 2.0
    overlap = sun_r + moon_r - separation_arcsec
    if overlap <= 0:
        return 0.0
    return min(overlap / sun_diam, 1.5)


def _classify_solar(separation_arcsec: float, sun_diam: float, moon_diam: float) -> EclipseType | None:
    if separation_arcsec >= sun_diam + moon_diam:
        return None
    if separation_arcsec < abs(moon_diam - sun_diam) * 0.25:
        return EclipseType.TOTAL if moon_diam >= sun_diam else EclipseType.ANNULAR
    if separation_arcsec < sun_diam + moon_diam:
        return EclipseType.PARTIAL
    return None


def _classify_lunar(separation_arcsec: float, sun_diam: float, moon_diam: float) -> EclipseType | None:
    # Full moon: Earth shadow falls on Moon when Sun-Earth-Moon align.
    # Approximate umbral cone using geocentric Sun-Moon separation at opposition.
    if separation_arcsec > 3600 * 3:
        return None
    if separation_arcsec < 1200:
        return EclipseType.TOTAL
    if separation_arcsec < 2400:
        return EclipseType.PARTIAL
    if separation_arcsec < 3600:
        return EclipseType.PENUMBRAL
    return None


def _find_min_separation_near(syzygy: ephem.Date, hours: int = 24, step_minutes: int = 15) -> tuple[ephem.Date, float, float, float]:
    best_dt = syzygy
    best_sep = float("inf")
    best_sun = 0.0
    best_moon = 0.0

    for minutes in range(-hours * 60, hours * 60 + 1, step_minutes):
        dt = syzygy + minutes / 1440.0
        sun = ephem.Sun(dt)
        moon = ephem.Moon(dt)
        sep = _separation_arcsec(sun, moon)
        if sep < best_sep:
            best_sep = sep
            best_dt = dt
            best_sun = float(sun.size)
            best_moon = float(moon.size)

    return best_dt, best_sep, best_sun, best_moon


def _make_event(
    event_date: date,
    kind: EclipseKind,
    eclipse_type: EclipseType,
    label: str | None = None,
    magnitude: float = 1.0,
) -> EclipseEvent:
    if label is None:
        prefix = "Major" if eclipse_type in {EclipseType.TOTAL, EclipseType.ANNULAR, EclipseType.HYBRID} else ""
        kind_name = "Solar" if kind == EclipseKind.SOLAR else "Lunar"
        type_name = eclipse_type.value.title()
        label = f"{prefix} {type_name} {kind_name} Eclipse".strip()
        if eclipse_type == EclipseType.TOTAL and kind == EclipseKind.SOLAR:
            label = "Major Solar Eclipse"
        elif eclipse_type == EclipseType.TOTAL and kind == EclipseKind.LUNAR:
            label = "Major Lunar Eclipse"

    is_major = eclipse_type in {EclipseType.TOTAL, EclipseType.ANNULAR, EclipseType.HYBRID}
    return EclipseEvent(
        date=event_date,
        kind=kind,
        eclipse_type=eclipse_type,
        label=label,
        symbol=ECLIPSE_SYMBOLS.get((kind, eclipse_type), "🌑"),
        magnitude=round(magnitude, 3),
        is_major=is_major,
    )


def _catalog_events(start: date, end: date) -> list[EclipseEvent]:
    events: list[EclipseEvent] = []
    for event_date, (kind, eclipse_type, label) in KNOWN_ECLIPSES.items():
        if start <= event_date <= end:
            events.append(_make_event(event_date, kind, eclipse_type, label=label))
    return events


def _detect_solar_eclipses(start: date, end: date) -> list[EclipseEvent]:
    """Detect solar eclipses algorithmically near new moons."""
    events: list[EclipseEvent] = []
    cursor = _to_ephem(start)
    end_dt = _to_ephem(end + timedelta(days=1))

    while cursor < end_dt:
        new_moon = ephem.next_new_moon(cursor)
        if new_moon > end_dt:
            break

        _, sep, sun_d, moon_d = _find_min_separation_near(new_moon)
        eclipse_type = _classify_solar(sep, sun_d, moon_d)
        if eclipse_type:
            event_date = ephem.Date(new_moon).datetime().date()
            if start <= event_date <= end:
                mag = _solar_eclipse_magnitude(sep, sun_d, moon_d)
                events.append(_make_event(event_date, EclipseKind.SOLAR, eclipse_type, magnitude=mag))

        cursor = new_moon + 1

    return events


def _detect_lunar_eclipses(start: date, end: date) -> list[EclipseEvent]:
    """Detect lunar eclipses algorithmically near full moons."""
    events: list[EclipseEvent] = []
    cursor = _to_ephem(start)
    end_dt = _to_ephem(end + timedelta(days=1))

    while cursor < end_dt:
        full_moon = ephem.next_full_moon(cursor)
        if full_moon > end_dt:
            break

        _, sep, sun_d, moon_d = _find_min_separation_near(full_moon)
        eclipse_type = _classify_lunar(sep, sun_d, moon_d)
        if eclipse_type and eclipse_type != EclipseType.PENUMBRAL:
            event_date = ephem.Date(full_moon).datetime().date()
            if start <= event_date <= end:
                mag = _solar_eclipse_magnitude(sep, sun_d, moon_d)
                events.append(_make_event(event_date, EclipseKind.LUNAR, eclipse_type, magnitude=mag))

        cursor = full_moon + 1

    return events


def get_eclipse_events(
    start: date,
    end: date,
    include_partial: bool = True,
    major_only: bool = False,
) -> list[EclipseEvent]:
    """
    Return eclipse events in a date range.

    Uses NASA catalog for accurate major eclipse labels, supplemented by
    algorithmic detection for partial events.
    """
    by_date: dict[date, EclipseEvent] = {}

    for event in _catalog_events(start, end):
        by_date[event.date] = event

    if include_partial:
        for event in _detect_solar_eclipses(start, end) + _detect_lunar_eclipses(start, end):
            if event.date not in by_date:
                by_date[event.date] = event

    events = sorted(by_date.values(), key=lambda e: e.date)

    if major_only:
        events = [e for e in events if e.is_major]

    if not include_partial:
        events = [e for e in events if e.eclipse_type != EclipseType.PARTIAL and e.eclipse_type != EclipseType.PENUMBRAL]

    return events


def get_next_eclipse(
    value: date | None = None,
    kind: EclipseKind | None = None,
    major_only: bool = False,
) -> EclipseEvent | None:
    """Return the next eclipse after the given date."""
    value = value or date.today()
    end = value + timedelta(days=365 * 3)
    events = get_eclipse_events(value, end, include_partial=not major_only, major_only=major_only)
    for event in events:
        if event.date >= value and (kind is None or event.kind == kind):
            return event
    return None


def nearest_eclipse(value: date | datetime, tolerance_days: int = 3) -> EclipseEvent | None:
    """Return nearest eclipse within tolerance days, if any."""
    target = _to_date(value)
    start = target - timedelta(days=tolerance_days)
    end = target + timedelta(days=tolerance_days)
    events = get_eclipse_events(start, end)
    if not events:
        return None
    return min(events, key=lambda e: abs((e.date - target).days))
