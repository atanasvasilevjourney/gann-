"""Convert planetary degrees into price levels near a reference price."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from gann_astro_engine.astro.ephemeris import snapshot


@dataclass(frozen=True)
class DegreePriceLevel:
    body: str
    longitude: float
    degree_mod: float
    block: float
    price: float
    frame: str


def default_modulus(reference_price: float) -> float:
    price = abs(reference_price)
    if price < 5:
        return 0.01
    if price < 50:
        return 1.0
    if price < 1000:
        return 10.0
    return 100.0


def degree_block(reference_price: float, modulus: float = 100.0) -> float:
    if modulus <= 0:
        raise ValueError("modulus must be positive")
    return (reference_price // modulus) * modulus


def convert_degree_to_prices(
    longitude: float,
    reference_price: float,
    modulus: float | None = None,
    harmonics: tuple[int, ...] = (0, 1, 2),
    mode: str = "block",
    points_per_degree: float = 1.0,
) -> list[float]:
    """
    Map a zodiac degree onto price.

    Modes:
      block: wrap degrees every 100 and place them on the reference price block
      points: price = points_per_degree * (longitude + 360*k)
      harmonic: same as points, using the instrument's default modulus as the degree scale
    """
    if mode == "block":
        modulus = default_modulus(reference_price) if modulus is None else modulus
        block = degree_block(reference_price, modulus)
        degree_mod = (longitude % 100.0) / 100.0 * modulus
        return [block + modulus * k + degree_mod for k in harmonics]

    scale = points_per_degree
    if mode == "harmonic":
        scale = default_modulus(reference_price) / 100.0 if modulus is None else modulus / 100.0
    elif mode != "points":
        raise ValueError(f"Unknown degree-price mode: {mode}")

    prices = []
    for k in range(0, 240):
        price = scale * (longitude + 360.0 * k)
        if reference_price * 0.7 <= price <= reference_price * 1.3:
            prices.append(price)
    return prices or [scale * longitude]


def calibrate_points_per_degree(price: float, longitude: float, max_harmonic: int = 200) -> list[dict]:
    """Return candidate points-per-degree scales that land a longitude on an observed price."""
    if price <= 0 or longitude < 0:
        raise ValueError("price must be positive and longitude non-negative")
    rows = []
    for harmonic in range(0, max_harmonic + 1):
        denom = longitude + 360.0 * harmonic
        if denom <= 0:
            continue
        scale = price / denom
        reconstructed = scale * denom
        rows.append(
            {
                "harmonic": harmonic,
                "points_per_degree": round(scale, 6),
                "reconstructed_price": round(reconstructed, 6),
            }
        )
    # Prefer scales near common Gann ratios, then the raw 1-degree candidates closest to price/longitude.
    preferred = [1.0, 10.0, 12.0, 30.0, 100.0, 144.0]
    rows.sort(key=lambda row: (min(abs(row["points_per_degree"] - p) for p in preferred), row["harmonic"]))
    return rows[:8]


def planetary_degree_levels(
    when: date,
    reference_price: float,
    frame: str = "geocentric",
    modulus: float | None = None,
    bodies: tuple[str, ...] | None = None,
    mode: str = "block",
    points_per_degree: float = 1.0,
) -> list[DegreePriceLevel]:
    modulus = default_modulus(reference_price) if modulus is None else modulus
    snap = snapshot(when)
    longitudes = snap["geocentric" if frame == "geocentric" else "heliocentric"]
    selected = bodies or tuple(longitudes.keys())
    levels: list[DegreePriceLevel] = []
    for body in selected:
        if body not in longitudes:
            continue
        lon = float(longitudes[body])
        for price in convert_degree_to_prices(
            lon,
            reference_price,
            modulus=modulus,
            mode=mode,
            points_per_degree=points_per_degree,
        ):
            if mode != "block" or reference_price - modulus <= price <= reference_price + 2 * modulus:
                levels.append(
                    DegreePriceLevel(
                        body=body,
                        longitude=round(lon, 4),
                        degree_mod=round((lon % 100.0) / 100.0 * modulus, 6),
                        block=degree_block(reference_price, modulus),
                        price=round(price, 6),
                        frame=frame,
                    )
                )
    return sorted(levels, key=lambda item: item.price)
