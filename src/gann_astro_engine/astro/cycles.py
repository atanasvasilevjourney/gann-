"""Retrograde stations, ingresses, lunations, and eclipses."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from gann_astro_engine.astro.ephemeris import angular_separation, longitude_table
from gann_astro_engine.core.types import CycleEvent

SIGNS = (
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
)


def _stamp(ts) -> datetime:
    return pd.Timestamp(ts).to_pydatetime().replace(tzinfo=timezone.utc)


def detect_stations(table: pd.DataFrame, frame: str = "geocentric") -> list[CycleEvent]:
    prefix = "geo_" if frame == "geocentric" else "helio_"
    events: list[CycleEvent] = []
    speed_cols = [c for c in table.columns if c.startswith(prefix) and c.endswith("_speed")]
    for col in speed_cols:
        body = col[len(prefix) : -6]
        if body in {"Sun", "Moon", "MeanNode"}:
            continue
        speeds = table[col]
        prev = speeds.shift(1)
        for ts, speed in speeds.iloc[1:].items():
            prev_speed = float(prev.loc[ts])
            cur = float(speed)
            if prev_speed == 0:
                continue
            if prev_speed > 0 >= cur:
                events.append(CycleEvent(timestamp=_stamp(ts), kind="station_retrograde", body=body, detail=frame))
            elif prev_speed < 0 <= cur:
                events.append(CycleEvent(timestamp=_stamp(ts), kind="station_direct", body=body, detail=frame))
    return events


def detect_ingresses(table: pd.DataFrame, frame: str = "geocentric") -> list[CycleEvent]:
    prefix = "geo_" if frame == "geocentric" else "helio_"
    events: list[CycleEvent] = []
    lon_cols = [c for c in table.columns if c.startswith(prefix) and c.endswith("_lon")]
    for col in lon_cols:
        body = col[len(prefix) : -4]
        lons = table[col]
        prev = lons.shift(1)
        for ts, lon in lons.iloc[1:].items():
            prev_lon = float(prev.loc[ts])
            cur = float(lon)
            prev_sign = int(prev_lon // 30) % 12
            cur_sign = int(cur // 30) % 12
            if cur_sign != prev_sign:
                events.append(
                    CycleEvent(
                        timestamp=_stamp(ts),
                        kind="ingress",
                        body=body,
                        detail=f"{SIGNS[cur_sign]} ({frame})",
                    )
                )
    return events


def detect_lunations(table: pd.DataFrame) -> list[CycleEvent]:
    events: list[CycleEvent] = []
    sep = [
        angular_separation(float(s), float(m))
        for s, m in zip(table["geo_Sun_lon"], table["geo_Moon_lon"])
    ]
    series = pd.Series(sep, index=table.index)
    prev = series.shift(1)
    for ts, value in series.iloc[1:].items():
        prev_val = float(prev.loc[ts])
        cur = float(value)
        # New moon: separation minimum near 0
        if prev_val > 8 and cur <= 8:
            events.append(CycleEvent(timestamp=_stamp(ts), kind="new_moon", body="Moon"))
        if prev_val < 172 and cur >= 172:
            events.append(CycleEvent(timestamp=_stamp(ts), kind="full_moon", body="Moon"))
    return events


def detect_eclipses(table: pd.DataFrame, lunations: list[CycleEvent] | None = None) -> list[CycleEvent]:
    lunations = lunations if lunations is not None else detect_lunations(table)
    events: list[CycleEvent] = []
    for item in lunations:
        day = pd.Timestamp(item.timestamp.date())
        if day not in table.index:
            continue
        row = table.loc[day]
        moon_lon = float(row["geo_Moon_lon"])
        node_lon = float(row["geo_TrueNode_lon"])
        dist_node = min(
            angular_separation(moon_lon, node_lon),
            angular_separation(moon_lon, (node_lon + 180.0) % 360.0),
        )
        if item.kind == "new_moon" and dist_node <= 18.0:
            kind = "solar_eclipse" if dist_node <= 11.0 else "solar_eclipse_partial"
            events.append(CycleEvent(timestamp=item.timestamp, kind=kind, body="Sun", detail=f"node_orb={dist_node:.2f}"))
        if item.kind == "full_moon" and dist_node <= 12.5:
            kind = "lunar_eclipse" if dist_node <= 6.0 else "lunar_eclipse_partial"
            events.append(CycleEvent(timestamp=item.timestamp, kind=kind, body="Moon", detail=f"node_orb={dist_node:.2f}"))
    return events


def detect_cycle_events(table: pd.DataFrame | None = None, start=None, end=None) -> list[CycleEvent]:
    table = table if table is not None else longitude_table(start, end)
    lunations = detect_lunations(table)
    events = []
    events.extend(detect_stations(table, "geocentric"))
    events.extend(detect_stations(table, "heliocentric"))
    events.extend(detect_ingresses(table, "geocentric"))
    events.extend(lunations)
    events.extend(detect_eclipses(table, lunations))
    start_day = table.index[0].date()
    end_day = table.index[-1].date()
    from gann_astro_engine.astro.timing import moon_conjunctions, moon_mars_oppositions

    for hit in moon_conjunctions(start_day, end_day, orb=1.0):
        events.append(
            CycleEvent(
                timestamp=datetime(hit.date.year, hit.date.month, hit.date.day, tzinfo=timezone.utc),
                kind="moon_conjunction",
                body="Moon",
                detail=hit.detail,
            )
        )
    for hit in moon_mars_oppositions(start_day, end_day, orb=2.0):
        events.append(
            CycleEvent(
                timestamp=datetime(hit.date.year, hit.date.month, hit.date.day, tzinfo=timezone.utc),
                kind="moon_mars_opposition",
                body="Moon",
                detail=hit.detail,
            )
        )
    return sorted(events, key=lambda event: event.timestamp)


def cycle_events_on_date(events: list[CycleEvent], day) -> list[CycleEvent]:
    return [event for event in events if event.timestamp.date() == day]
