"""Planetary positions and celestial aspects for financial astrology."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

import ephem


PLANETS = {
    "Sun": ephem.Sun,
    "Moon": ephem.Moon,
    "Mercury": ephem.Mercury,
    "Venus": ephem.Venus,
    "Mars": ephem.Mars,
    "Jupiter": ephem.Jupiter,
    "Saturn": ephem.Saturn,
}


class Aspect(str, Enum):
    CONJUNCTION = "conjunction"
    SEXTILE = "sextile"
    SQUARE = "square"
    TRINE = "trine"
    OPPOSITION = "opposition"


ASPECT_ANGLES = {
    Aspect.CONJUNCTION: 0,
    Aspect.SEXTILE: 60,
    Aspect.SQUARE: 90,
    Aspect.TRINE: 120,
    Aspect.OPPOSITION: 180,
}

ASPECT_ORBS = {
    Aspect.CONJUNCTION: 8,
    Aspect.SEXTILE: 4,
    Aspect.SQUARE: 6,
    Aspect.TRINE: 6,
    Aspect.OPPOSITION: 8,
}


@dataclass(frozen=True)
class PlanetPosition:
    name: str
    longitude: float
    latitude: float
    sign: str
    sign_degree: float


@dataclass(frozen=True)
class CelestialAspect:
    planet_a: str
    planet_b: str
    aspect: Aspect
    angle: float
    orb: float


ZODIAC = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]


def _to_ephem(value: date | datetime) -> ephem.Date:
    if isinstance(value, datetime):
        return ephem.Date(value)
    return ephem.Date(datetime.combine(value, datetime.min.time()))


def longitude_to_sign(longitude_deg: float) -> tuple[str, float]:
    """Convert ecliptic longitude to zodiac sign and degree within sign."""
    longitude_deg = longitude_deg % 360
    sign_index = int(longitude_deg // 30)
    sign_degree = longitude_deg % 30
    return ZODIAC[sign_index], round(sign_degree, 2)


def get_planet_positions(value: date | datetime) -> list[PlanetPosition]:
    """Return ecliptic positions for major planets on a given date."""
    dt = _to_ephem(value)
    positions: list[PlanetPosition] = []

    for name, body_cls in PLANETS.items():
        body = body_cls(dt)
        lon = float(ephem.Ecliptic(body).lon) * 180 / 3.141592653589793
        lat = float(ephem.Ecliptic(body).lat) * 180 / 3.141592653589793
        sign, sign_deg = longitude_to_sign(lon)
        positions.append(
            PlanetPosition(
                name=name,
                longitude=round(lon, 2),
                latitude=round(lat, 2),
                sign=sign,
                sign_degree=sign_deg,
            )
        )

    return positions


def _angular_distance(a: float, b: float) -> float:
    diff = abs(a - b) % 360
    return min(diff, 360 - diff)


def detect_aspects(
    positions: list[PlanetPosition],
    aspects: list[Aspect] | None = None,
) -> list[CelestialAspect]:
    """Detect major aspects between planet pairs."""
    aspects = aspects or list(Aspect)
    results: list[CelestialAspect] = []

    for i, planet_a in enumerate(positions):
        for planet_b in positions[i + 1:]:
            distance = _angular_distance(planet_a.longitude, planet_b.longitude)
            for aspect in aspects:
                target = ASPECT_ANGLES[aspect]
                orb = abs(distance - target)
                if orb <= ASPECT_ORBS[aspect]:
                    results.append(
                        CelestialAspect(
                            planet_a=planet_a.name,
                            planet_b=planet_b.name,
                            aspect=aspect,
                            angle=round(distance, 2),
                            orb=round(orb, 2),
                        )
                    )

    return sorted(results, key=lambda a: a.orb)


def get_celestial_snapshot(value: date | datetime) -> dict:
    """Return a full celestial snapshot: planet positions and active aspects."""
    positions = get_planet_positions(value)
    aspects = detect_aspects(positions)
    return {
        "date": value if isinstance(value, date) else value.date(),
        "planets": positions,
        "aspects": aspects,
    }
