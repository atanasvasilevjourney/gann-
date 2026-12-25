"""Ellipse geometry and arc-length time projections."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, sin, sqrt

from scipy.integrate import quad

ANGLE_MILESTONES = (90.0, 180.0, 270.0, 360.0)


@dataclass(frozen=True)
class EllipseProjection:
    angle_deg: float
    arc_bars: float
    rounded_bars: int


@dataclass(frozen=True)
class EllipseModel:
    major_diameter: float
    minor_diameter: float
    semi_major: float
    semi_minor: float
    focus: float
    eccentricity: float
    projections: tuple[EllipseProjection, ...]


def _arc_integrand(theta: float, semi_major: float, semi_minor: float) -> float:
    return sqrt((semi_major * sin(theta)) ** 2 + (semi_minor * cos(theta)) ** 2)


def arc_length(semi_major: float, semi_minor: float, angle_deg: float) -> float:
    """Arc length from parameter 0 to angle_deg along x=a cos t, y=b sin t."""
    if semi_major <= 0 or semi_minor <= 0:
        raise ValueError("semi-axes must be positive")
    if semi_minor > semi_major:
        semi_major, semi_minor = semi_minor, semi_major
    phi = radians(angle_deg)
    value, _ = quad(lambda t: _arc_integrand(t, semi_major, semi_minor), 0.0, phi, epsabs=1e-8)
    return float(value)


def build_ellipse(
    major_diameter: float,
    minor_diameter: float,
    angles: tuple[float, ...] = ANGLE_MILESTONES,
) -> EllipseModel:
    if major_diameter <= 0 or minor_diameter <= 0:
        raise ValueError("diameters must be positive")
    major = max(major_diameter, minor_diameter)
    minor = min(major_diameter, minor_diameter)
    semi_major = major / 2.0
    semi_minor = minor / 2.0
    focus = sqrt(semi_major ** 2 - semi_minor ** 2)
    eccentricity = focus / semi_major
    projections = tuple(
        EllipseProjection(
            angle_deg=angle,
            arc_bars=arc_length(semi_major, semi_minor, angle),
            rounded_bars=int(round(arc_length(semi_major, semi_minor, angle))),
        )
        for angle in angles
    )
    return EllipseModel(
        major_diameter=major,
        minor_diameter=minor,
        semi_major=semi_major,
        semi_minor=semi_minor,
        focus=focus,
        eccentricity=eccentricity,
        projections=projections,
    )


def convert_bars(bars: float, source_minutes: int, target_minutes: int) -> float:
    """Convert a bar count from one timeframe to another without changing elapsed time."""
    if source_minutes <= 0 or target_minutes <= 0:
        raise ValueError("timeframe minutes must be positive")
    return bars * (source_minutes / target_minutes)
