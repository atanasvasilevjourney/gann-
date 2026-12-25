"""NASA JPL ephemeris engine using Skyfield (DE440s)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from math import atan2, cos, degrees, radians, sin
from pathlib import Path

import numpy as np
import pandas as pd
from skyfield.api import Loader
from skyfield.framelib import ecliptic_frame

from gann_astro_engine.config import load_config

GEOCENTRIC_BODIES = {
    "Sun": "sun",
    "Moon": "moon",
    "Mercury": "mercury",
    "Venus": "venus",
    "Mars": "mars barycenter",
    "Jupiter": "jupiter barycenter",
    "Saturn": "saturn barycenter",
    "Uranus": "uranus barycenter",
    "Neptune": "neptune barycenter",
    "Pluto": "pluto barycenter",
}

HELIOCENTRIC_BODIES = {
    "Mercury": "mercury",
    "Venus": "venus",
    "Mars": "mars barycenter",
    "Jupiter": "jupiter barycenter",
    "Saturn": "saturn barycenter",
    "Uranus": "uranus barycenter",
    "Neptune": "neptune barycenter",
    "Pluto": "pluto barycenter",
}

INNER_BODIES = {"Sun", "Moon", "Mercury", "Venus", "Mars", "MeanNode", "TrueNode"}
OUTER_BODIES = {"Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"}


def _cache_dir() -> Path:
    cfg = load_config()
    cache = Path(cfg.get("ephemeris", {}).get("cache_dir", ".cache/skyfield"))
    if not cache.is_absolute():
        cache = Path.cwd() / cache
    cache.mkdir(parents=True, exist_ok=True)
    return cache


@lru_cache(maxsize=1)
def load_kernel():
    """Load DE440s, downloading into the local cache on first use."""
    cfg = load_config()
    kernel = cfg.get("ephemeris", {}).get("kernel", "de440s.bsp")
    loader = Loader(str(_cache_dir()))
    ts = loader.timescale()
    eph = loader(kernel)
    return ts, eph


def _normalize_lon(degrees_value: float) -> float:
    return float(degrees_value) % 360.0


def _wrap_delta(delta: float) -> float:
    return (delta + 180.0) % 360.0 - 180.0


def angular_separation(lon_a: float, lon_b: float) -> float:
    return min(abs(lon_a - lon_b) % 360.0, 360.0 - abs(lon_a - lon_b) % 360.0)


def mean_north_node_longitude(jd: float) -> float:
    """IAU mean longitude of the Moon's ascending node."""
    t = (jd - 2451545.0) / 36525.0
    omega = 125.04452 - 1934.136261 * t + 0.0020708 * t * t + (t * t * t) / 450000.0
    return _normalize_lon(omega)


def _ecliptic_xyz(lat_deg: float, lon_deg: float, distance: float) -> np.ndarray:
    lat = radians(lat_deg)
    lon = radians(lon_deg)
    return np.array(
        [
            distance * cos(lat) * cos(lon),
            distance * cos(lat) * sin(lon),
            distance * sin(lat),
        ]
    )


def true_north_node_longitude(ts, eph, t) -> float:
    """Osculating true node from the Moon's ecliptic position and velocity."""
    earth = eph["earth"]
    moon = eph["moon"]

    def _state(time):
        apparent = earth.at(time).observe(moon).apparent()
        lat, lon, dist = apparent.frame_latlon(ecliptic_frame)
        return _ecliptic_xyz(lat.degrees, lon.degrees, dist.au)

    t2 = ts.tt_jd(t.tt + 1.0 / 24.0)
    r1 = _state(t)
    r2 = _state(t2)
    velocity = r2 - r1
    h = np.cross(r1, velocity)
    # Node vector n = k × h = (-h_y, h_x, 0)
    lon = degrees(atan2(h[0], -h[1]))
    return _normalize_lon(lon)


def _observe_geocentric(eph, body_key: str, t):
    earth = eph["earth"]
    apparent = earth.at(t).observe(eph[body_key]).apparent()
    lat, lon, dist = apparent.frame_latlon(ecliptic_frame)
    return float(lat.degrees), _normalize_lon(lon.degrees), float(dist.au)


def _observe_heliocentric(eph, body_key: str, t):
    lat, lon, dist = eph[body_key].at(t).frame_latlon(ecliptic_frame)
    return float(lat.degrees), _normalize_lon(lon.degrees), float(dist.au)


def _times_for_dates(ts, dates: list[date], hour_utc: int) -> object:
    return ts.utc([d.year for d in dates], [d.month for d in dates], [d.day for d in dates], hour_utc)


def longitude_table(
    start: date,
    end: date,
    hour_utc: int = 0,
    include_heliocentric: bool = True,
) -> pd.DataFrame:
    """
    Vectorized daily ecliptic longitudes and speeds.

    hour_utc=0 is 00:00 UTC; hour_utc=21 approximates the NY cash close.
    """
    if end < start:
        raise ValueError("end must be on or after start")

    ts, eph = load_kernel()
    dates: list[date] = []
    cursor = start
    while cursor <= end:
        dates.append(cursor)
        cursor += timedelta(days=1)

    t = _times_for_dates(ts, dates, hour_utc)
    t_next = ts.utc(
        [d.year for d in dates],
        [d.month for d in dates],
        [d.day for d in dates],
        hour_utc + 24,
    )

    rows: dict[str, list[float] | list[date]] = {"date": dates}

    earth = eph["earth"]
    for name, key in GEOCENTRIC_BODIES.items():
        apparent = earth.at(t).observe(eph[key]).apparent()
        _, lon, _ = apparent.frame_latlon(ecliptic_frame)
        apparent_next = earth.at(t_next).observe(eph[key]).apparent()
        _, lon_next, _ = apparent_next.frame_latlon(ecliptic_frame)
        lon_deg = np.array(lon.degrees) % 360.0
        speed = np.array([_wrap_delta(b - a) for a, b in zip(lon_deg, np.array(lon_next.degrees) % 360.0)])
        rows[f"geo_{name}_lon"] = lon_deg.tolist()
        rows[f"geo_{name}_speed"] = speed.tolist()

    mean_nodes = [mean_north_node_longitude(float(jd)) for jd in t.tt]
    mean_nodes_next = [mean_north_node_longitude(float(jd)) for jd in t_next.tt]
    rows["geo_MeanNode_lon"] = mean_nodes
    rows["geo_MeanNode_speed"] = [_wrap_delta(b - a) for a, b in zip(mean_nodes, mean_nodes_next)]

    true_nodes = [true_north_node_longitude(ts, eph, t[i]) for i in range(len(dates))]
    true_nodes_next = [true_north_node_longitude(ts, eph, t_next[i]) for i in range(len(dates))]
    rows["geo_TrueNode_lon"] = true_nodes
    rows["geo_TrueNode_speed"] = [_wrap_delta(b - a) for a, b in zip(true_nodes, true_nodes_next)]

    if include_heliocentric:
        for name, key in HELIOCENTRIC_BODIES.items():
            latlon = eph[key].at(t).frame_latlon(ecliptic_frame)
            lon_deg = np.array(latlon[1].degrees) % 360.0
            latlon_next = eph[key].at(t_next).frame_latlon(ecliptic_frame)
            lon_next = np.array(latlon_next[1].degrees) % 360.0
            speed = np.array([_wrap_delta(b - a) for a, b in zip(lon_deg, lon_next)])
            rows[f"helio_{name}_lon"] = lon_deg.tolist()
            rows[f"helio_{name}_speed"] = speed.tolist()

    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.set_index("date")


def snapshot(when: date | datetime, hour_utc: int = 0) -> dict[str, dict[str, float]]:
    """Single-timestamp longitude snapshot."""
    if isinstance(when, datetime):
        target = when.date()
        hour_utc = when.hour
    else:
        target = when
    table = longitude_table(target, target, hour_utc=hour_utc)
    row = table.iloc[0]
    geo = {}
    helio = {}
    for col, value in row.items():
        if col.startswith("geo_") and col.endswith("_lon"):
            geo[col[4:-4]] = float(value)
        if col.startswith("helio_") and col.endswith("_lon"):
            helio[col[6:-4]] = float(value)
    return {"geocentric": geo, "heliocentric": helio}


def moon_distance_km(when: datetime) -> float:
    """Geocentric Moon distance in kilometres at a timezone-aware instant."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    ts, eph = load_kernel()
    t = ts.from_datetime(when.astimezone(timezone.utc))
    return float(eph["earth"].at(t).observe(eph["moon"]).apparent().distance().km)


def sun_longitude_on(when: date, hour_utc: int = 12) -> float:
    ts, eph = load_kernel()
    t = ts.utc(when.year, when.month, when.day, hour_utc)
    _, lon, _ = _observe_geocentric(eph, "sun", t)
    return lon
