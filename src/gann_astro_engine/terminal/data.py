"""Terminal payloads: sky state, natal charts, and intraday timing windows."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from gann_astro_engine.astro.ascendant import ascendant_longitude
from gann_astro_engine.astro.aspects import ASPECTS, detect_aspects
from gann_astro_engine.astro.ephemeris import angular_separation, longitude_table, snapshot
from gann_astro_engine.astro.timing import conjunction_clusters, moon_conjunctions

SIGNS = (
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
)

HOUSE_MEANINGS = {
    1: "Self and appearance",
    2: "Money and values",
    3: "Communication and short travel",
    4: "Home and foundations",
    5: "Creativity and risk",
    6: "Work and health routines",
    7: "Partnerships",
    8: "Shared resources and transformation",
    9: "Beliefs, travel, and study",
    10: "Career and legacy",
    11: "Friends and networks",
    12: "Rest, retreat, and the unseen",
}

PLANET_MEANINGS = {
    "Sun": "Vitality and purpose",
    "Moon": "Mood, cycles, and public tone",
    "Mercury": "Communication and trade",
    "Venus": "Value, money, and attraction",
    "Mars": "Drive, conflict, and action",
    "Jupiter": "Expansion and confidence",
    "Saturn": "Limits, structure, and time",
    "Uranus": "Disruption and surprise",
    "Neptune": "Narrative, liquidity, and fog",
    "Pluto": "Power and deep transformation",
    "MeanNode": "Mean lunar node, Rahu in Vedic use",
    "TrueNode": "True lunar node",
}

ASPECT_MEANINGS = {
    "conjunction": "0° — planets occupy the same degree",
    "sextile": "60° — a cooperative angle",
    "square": "90° — friction or a decision point",
    "trine": "120° — an easy flow",
    "opposition": "180° — planets stand across from each other",
}

# Demo profile from the walkthrough. Not a real person's chart.
DEMO_PROFILE = {
    "name": "John Doe",
    "birth_date": "1990-08-15",
    "birth_time": "08:30",
    "city": "New York",
    "latitude": 40.7128,
    "longitude": -74.0060,
    "timezone": "America/New_York",
}


def lahiri_ayanamsa(when: date) -> float:
    """Approximate Lahiri ayanamsa in degrees."""
    years = when.year + (when.timetuple().tm_yday / 365.25) - 2000.0
    return 23.857083 + years * 0.013969


def sign_name(longitude: float) -> str:
    return SIGNS[int(longitude % 360.0 // 30)]


def equal_house(longitude: float, ascendant: float) -> int:
    return int(((longitude - ascendant) % 360.0) // 30.0) + 1


def _planet_rows(longitudes: dict[str, float], ascendant: float | None = None, speeds: dict[str, float] | None = None) -> list[dict]:
    rows = []
    for name, lon in longitudes.items():
        row = {
            "name": name,
            "longitude": round(lon, 2),
            "sign": sign_name(lon),
            "degree_in_sign": round(lon % 30.0, 2),
            "meaning": PLANET_MEANINGS.get(name, ""),
            "retrograde": bool(speeds and speeds.get(name, 0) < 0),
        }
        if ascendant is not None:
            house = equal_house(lon, ascendant)
            row["house"] = house
            row["house_meaning"] = HOUSE_MEANINGS[house]
        rows.append(row)
    return rows


def sky_payload(when: date | None = None) -> dict:
    when = when or date.today()
    table = longitude_table(when, when)
    row = table.iloc[0]
    geo = {col[4:-4]: float(row[col]) for col in table.columns if col.startswith("geo_") and col.endswith("_lon")}
    speeds = {col[4:-6]: float(row[col]) for col in table.columns if col.startswith("geo_") and col.endswith("_speed")}
    aspects = detect_aspects(when, when, frames=("geocentric",), inner_orb=2.0, outer_orb=1.0, table=table)
    major = [a for a in aspects if a.aspect in {"conjunction", "sextile", "square", "trine", "opposition"}]
    moon = geo.get("Moon", 0.0)
    sun = geo.get("Sun", 0.0)
    phase_angle = (moon - sun) % 360.0
    return {
        "date": when.isoformat(),
        "planets": _planet_rows(geo, speeds=speeds),
        "aspects": [
            {
                "body_a": item.body_a,
                "body_b": item.body_b,
                "aspect": item.aspect,
                "orb": item.orb,
                "meaning": ASPECT_MEANINGS.get(item.aspect, item.aspect),
            }
            for item in sorted(major, key=lambda a: a.orb)
        ],
        "moon_phase_angle": round(phase_angle, 2),
        "nodes": {
            "rahu": round(geo.get("TrueNode", 0.0), 2),
            "ketu": round((geo.get("TrueNode", 0.0) + 180.0) % 360.0, 2),
        },
    }


def natal_payload(profile: dict | None = None, zodiac: str = "western") -> dict:
    profile = profile or DEMO_PROFILE
    tz = ZoneInfo(profile.get("timezone", "America/New_York"))
    local = datetime.fromisoformat(f"{profile['birth_date']}T{profile['birth_time']}").replace(tzinfo=tz)
    utc = local.astimezone(timezone.utc)
    snap = snapshot(utc)
    tropical = snap["geocentric"]
    ayanamsa = lahiri_ayanamsa(local.date())
    longitudes = tropical if zodiac == "western" else {k: (v - ayanamsa) % 360.0 for k, v in tropical.items()}
    asc = ascendant_longitude(utc, float(profile["latitude"]), float(profile["longitude"]))
    if zodiac != "western":
        asc = (asc - ayanamsa) % 360.0
    houses = [
        {
            "house": i,
            "cusp": round((asc + (i - 1) * 30.0) % 360.0, 2),
            "sign": sign_name(asc + (i - 1) * 30.0),
            "meaning": HOUSE_MEANINGS[i],
        }
        for i in range(1, 13)
    ]
    return {
        "profile": {k: profile[k] for k in ("name", "birth_date", "birth_time", "city")},
        "zodiac": zodiac,
        "house_system": "equal",
        "ayanamsa": round(ayanamsa, 4) if zodiac != "western" else 0.0,
        "ascendant": round(asc, 2),
        "ascendant_sign": sign_name(asc),
        "houses": houses,
        "planets": _planet_rows(longitudes, ascendant=asc),
        "note": "Reference chart only. Equal houses. Not a personal forecast.",
    }


def _session_bounds(day: date) -> tuple[datetime, datetime]:
    eastern = ZoneInfo("America/New_York")
    start = datetime(day.year, day.month, day.day, 9, 30, tzinfo=eastern)
    end = datetime(day.year, day.month, day.day, 16, 0, tzinfo=eastern)
    return start, end


def timing_payload(day: date | None = None) -> dict:
    """Intraday watch windows from timed lunar contacts. Not price predictions."""
    day = day or date.today()
    start, end = _session_bounds(day)
    windows = []
    # Reuse hourly moon conjunctions, then refine to the session with a coarse scan.
    hits = moon_conjunctions(day, day, orb=1.5)
    pacific = ZoneInfo("America/Los_Angeles")
    for hit in hits:
        # Place the window at the session open if the exact minute is unknown,
        # and label it as a day-level lunar contact. A finer clock is added below.
        windows.append(
            {
                "label": hit.detail,
                "kind": "lunar_contact",
                "note": "Lunar contact during the session date. Watch the reaction; a turn is not required.",
            }
        )

    # 15-minute scan of Moon-Sun and Moon-Mars separation minima inside the cash session.
    from gann_astro_engine.astro.ephemeris import load_kernel
    from skyfield.framelib import ecliptic_frame

    ts, eph = load_kernel()
    earth = eph["earth"]
    cursor = start
    samples = []
    while cursor <= end:
        t = ts.from_datetime(cursor.astimezone(timezone.utc))
        moon = float(earth.at(t).observe(eph["moon"]).apparent().frame_latlon(ecliptic_frame)[1].degrees) % 360.0
        sun = float(earth.at(t).observe(eph["sun"]).apparent().frame_latlon(ecliptic_frame)[1].degrees) % 360.0
        mars = float(earth.at(t).observe(eph["mars barycenter"]).apparent().frame_latlon(ecliptic_frame)[1].degrees) % 360.0
        samples.append((cursor, angular_separation(moon, sun), angular_separation(moon, mars)))
        cursor += timedelta(minutes=15)

    timed = [_window(start, pacific, "Cash session open", 0.0)]
    if samples:
        sun_best = min(samples, key=lambda item: item[1])
        mars_best = min(samples, key=lambda item: min(item[2], abs(item[2] - 180.0)))
        timed.append(_window(sun_best[0], pacific, "Closest Moon-Sun angle in session", sun_best[1]))
        mars_orb = min(mars_best[2], abs(mars_best[2] - 180.0))
        mars_label = "Closest Moon-Mars opposition in session" if abs(mars_best[2] - 180.0) < mars_best[2] else "Closest Moon-Mars angle in session"
        timed.append(_window(mars_best[0], pacific, mars_label, mars_orb))
    timed.append(_window(end, pacific, "Cash session close", 0.0))

    clusters = conjunction_clusters(day, day, orb=1.5, min_cluster=1)
    return {
        "date": day.isoformat(),
        "session": "US cash session 09:30-16:00 America/New_York",
        "windows": timed,
        "day_contacts": windows,
        "clusters": [{"detail": item.detail, "kind": item.kind} for item in clusters],
        "note": "Windows mark times to watch price. They do not forecast a high, a low, or a trade.",
    }


def _window(stamp: datetime, pacific: ZoneInfo, label: str, orb: float) -> dict:
    return {
        "eastern": stamp.strftime("%H:%M"),
        "pacific": stamp.astimezone(pacific).strftime("%H:%M"),
        "label": label,
        "orb": round(orb, 2),
        "note": "Timing window only. Confirm with the chart before treating it as a turn.",
    }


def manual_payload() -> dict:
    return {
        "houses": HOUSE_MEANINGS,
        "planets": PLANET_MEANINGS,
        "aspects": ASPECT_MEANINGS,
        "gann_note": "Earth rotates about 1 degree every 4 minutes, 360 degrees in 1,440 minutes. That count is a clock, not a trade signal.",
        "moon_note": "A full moon is a cycle marker. It can coincide with a climax, a high, or a low. Price still has to confirm.",
    }
