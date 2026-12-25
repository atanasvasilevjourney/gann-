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
) -> list[float]:
    """
    Map a zodiac degree onto the price block around the reference.

    Degrees wrap every 100°. The block size scales with the instrument:
    100 points for indices, 0.01 for FX pairs near 1.0.
    """
    modulus = default_modulus(reference_price) if modulus is None else modulus
    block = degree_block(reference_price, modulus)
    degree_mod = (longitude % 100.0) / 100.0 * modulus
    return [block + modulus * k + degree_mod for k in harmonics]


def planetary_degree_levels(
    when: date,
    reference_price: float,
    frame: str = "geocentric",
    modulus: float | None = None,
    bodies: tuple[str, ...] | None = None,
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
        for price in convert_degree_to_prices(lon, reference_price, modulus=modulus):
            if reference_price - modulus <= price <= reference_price + 2 * modulus:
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
