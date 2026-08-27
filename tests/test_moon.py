"""Tests for lunar phase calculations."""

from datetime import date

from gann.moon import MoonPhase, get_moon_events, get_moon_snapshot


def test_moon_snapshot_returns_valid_phase():
    snap = get_moon_snapshot(date(2026, 8, 1))
    assert snap.phase in MoonPhase
    assert 0.0 <= snap.illumination <= 1.0
    assert snap.symbol
    assert snap.label


def test_moon_events_in_range():
    events = get_moon_events(date(2026, 7, 1), date(2026, 9, 1))
    assert len(events) >= 4
    phases = {e.phase for e in events}
    assert MoonPhase.NEW in phases
    assert MoonPhase.FULL in phases
    for event in events:
        assert date(2026, 7, 1) <= event.date <= date(2026, 9, 1)


def test_nearest_major_phase():
    snap = get_moon_snapshot(date(2026, 8, 15))
    assert snap.nearest_major in {MoonPhase.NEW, MoonPhase.FULL}
    assert snap.days_to_nearest_major >= 0
