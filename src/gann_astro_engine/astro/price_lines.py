"""Convert planetary longitudes into harmonic price bands."""

from __future__ import annotations

from gann_astro_engine.core.types import PlanetaryPriceLine

DEFAULT_COMPOSITES = (
    ("Mars", "Jupiter", "Saturn"),
    ("Jupiter", "Saturn"),
    ("Sun", "Jupiter"),
)


def price_line_scale(market_price: float) -> float:
    """Choose a conversion so 1° harmonics can bracket typical asset prices."""
    if market_price <= 0:
        raise ValueError("market_price must be positive")
    if market_price >= 20000:
        return 10.0
    if market_price >= 200:
        return 1.0
    if market_price >= 20:
        return 0.1
    scale = 0.001
    while scale * 360.0 > market_price * 8.0 and scale > 1e-8:
        scale /= 10.0
    while scale * 360.0 < market_price / 4.0 and scale < 1.0:
        scale *= 10.0
    return scale


def harmonic_prices(
    longitude: float,
    market_price: float,
    scale: float | None = None,
    bracket_pct: float = 30.0,
) -> list[tuple[int, float]]:
    s = scale if scale is not None else price_line_scale(market_price)
    low = market_price * (1.0 - bracket_pct / 100.0)
    high = market_price * (1.0 + bracket_pct / 100.0)
    results: list[tuple[int, float]] = []
    # Search a generous harmonic window
    max_k = int(high / max(s, 1e-9) / 360.0) + 3
    min_k = max(0, int(low / max(s, 1e-9) / 360.0) - 3)
    for k in range(min_k, max_k + 1):
        price = s * (longitude + 360.0 * k)
        if low <= price <= high:
            results.append((k, price))
    return results


def planetary_price_lines(
    longitudes: dict[str, float],
    market_price: float,
    scale: float | None = None,
    bracket_pct: float = 30.0,
) -> list[PlanetaryPriceLine]:
    s = scale if scale is not None else price_line_scale(market_price)
    lines: list[PlanetaryPriceLine] = []
    for body, lon in longitudes.items():
        for harmonic, price in harmonic_prices(lon, market_price, scale=s, bracket_pct=bracket_pct):
            lines.append(
                PlanetaryPriceLine(
                    body=body,
                    harmonic=harmonic,
                    scale=s,
                    price=round(price, 6),
                    longitude=lon,
                )
            )
    return sorted(lines, key=lambda line: line.price)


def composite_longitude(longitudes: dict[str, float], bodies: tuple[str, ...]) -> float | None:
    values = [longitudes[b] for b in bodies if b in longitudes]
    if len(values) != len(bodies):
        return None
    # Mean of circular longitudes
    from math import atan2, cos, radians, sin, degrees

    x = sum(cos(radians(v)) for v in values)
    y = sum(sin(radians(v)) for v in values)
    return degrees(atan2(y, x)) % 360.0


def composite_price_lines(
    longitudes: dict[str, float],
    market_price: float,
    composites: tuple[tuple[str, ...], ...] = DEFAULT_COMPOSITES,
    scale: float | None = None,
) -> list[PlanetaryPriceLine]:
    s = scale if scale is not None else price_line_scale(market_price)
    lines: list[PlanetaryPriceLine] = []
    for bodies in composites:
        lon = composite_longitude(longitudes, bodies)
        if lon is None:
            continue
        label = "-".join(bodies)
        for harmonic, price in harmonic_prices(lon, market_price, scale=s):
            lines.append(
                PlanetaryPriceLine(
                    body=label,
                    harmonic=harmonic,
                    scale=s,
                    price=round(price, 6),
                    longitude=lon,
                )
            )
    return lines


def nearest_line_distance(price: float, lines: list[PlanetaryPriceLine]) -> tuple[PlanetaryPriceLine | None, float]:
    if not lines:
        return None, float("inf")
    nearest = min(lines, key=lambda line: abs(line.price - price))
    return nearest, abs(nearest.price - price)
