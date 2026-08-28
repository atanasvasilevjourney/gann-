"""Tests for eclipse detection."""

from datetime import date

from gann.eclipses import EclipseKind, EclipseType, get_eclipse_events, get_next_eclipse


def test_april_2024_total_solar_eclipse():
    events = get_eclipse_events(date(2024, 4, 1), date(2024, 4, 30))
    solar = [e for e in events if e.kind == EclipseKind.SOLAR]
    assert len(solar) >= 1
    major = [e for e in solar if e.date == date(2024, 4, 8)]
    assert major, "Expected April 8 2024 solar eclipse"
    assert major[0].eclipse_type == EclipseType.TOTAL
    assert major[0].label == "Major Solar Eclipse"
    assert major[0].is_major


def test_major_only_filter():
    events = get_eclipse_events(date(2024, 1, 1), date(2024, 12, 31), major_only=True)
    assert all(e.is_major for e in events)
    assert any(e.date == date(2024, 4, 8) for e in events)


def test_next_eclipse():
    nxt = get_next_eclipse(date(2024, 4, 1), kind=EclipseKind.SOLAR)
    assert nxt is not None
    assert nxt.date == date(2024, 4, 8)
