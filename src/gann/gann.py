"""Gann time cycles, angles, and square-of-nine calculations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import sqrt

import numpy as np
import pandas as pd


GANN_ANGLES = {
    "1x8": 1 / 8,
    "1x4": 1 / 4,
    "1x3": 1 / 3,
    "1x2": 1 / 2,
    "1x1": 1.0,
    "2x1": 2.0,
    "3x1": 3.0,
    "4x1": 4.0,
    "8x1": 8.0,
}

DEFAULT_TIME_CYCLES = [7, 14, 21, 30, 45, 60, 90, 120, 144, 180, 270, 360]


@dataclass(frozen=True)
class GannAngleLine:
    name: str
    slope: float
    dates: list[date]
    prices: list[float]


@dataclass(frozen=True)
class GannTimeCycle:
    pivot_date: date
    cycle_days: int
    target_date: date


@dataclass(frozen=True)
class SquareOfNineLevel:
    angle_degrees: float
    price: float


def gann_angle_price(pivot_price: float, pivot_day_index: int, day_index: int, slope: float) -> float:
    """Price on a Gann angle line: 1 unit of price per `slope` units of time."""
    return pivot_price + (day_index - pivot_day_index) * slope


def compute_gann_angles(
    pivot_date: date,
    pivot_price: float,
    dates: list[date],
    angles: dict[str, float] | None = None,
) -> list[GannAngleLine]:
    """Compute Gann fan angle lines from a pivot point."""
    angles = angles or GANN_ANGLES
    day_index = {d: i for i, d in enumerate(dates)}
    if pivot_date not in day_index:
        raise ValueError(f"pivot_date {pivot_date} not in dates range")

    pivot_idx = day_index[pivot_date]
    lines: list[GannAngleLine] = []

    for name, slope in angles.items():
        prices = [
            gann_angle_price(pivot_price, pivot_idx, day_index[d], slope)
            for d in dates
            if d >= pivot_date
        ]
        valid_dates = [d for d in dates if d >= pivot_date]
        lines.append(GannAngleLine(name=name, slope=slope, dates=valid_dates, prices=prices))

    return lines


def compute_time_cycles(
    pivot_date: date,
    cycles: list[int] | None = None,
    count: int = 3,
) -> list[GannTimeCycle]:
    """Generate forward Gann time cycle dates from a pivot."""
    cycles = cycles or DEFAULT_TIME_CYCLES
    results: list[GannTimeCycle] = []
    for cycle_days in cycles:
        for multiplier in range(1, count + 1):
            offset = cycle_days * multiplier
            results.append(
                GannTimeCycle(
                    pivot_date=pivot_date,
                    cycle_days=cycle_days,
                    target_date=pivot_date + timedelta(days=offset),
                )
            )
    return sorted(results, key=lambda c: c.target_date)


def square_of_nine_levels(center_price: float, steps: int = 8) -> list[SquareOfNineLevel]:
    """
    Calculate Square of Nine support/resistance levels.

    W.D. Gann's square spirals outward from a center price. Each 45° rotation
    represents a key harmonic level.
    """
    if center_price <= 0:
        raise ValueError("center_price must be positive")

    center = sqrt(center_price)
    levels: list[SquareOfNineLevel] = []

    for i in range(-steps, steps + 1):
        if i == 0:
            continue
        angle = i * 45.0
        # Each step on the square adds 2 to the root, then squared
        price = (center + i * 0.25) ** 2
        levels.append(SquareOfNineLevel(angle_degrees=angle, price=round(price, 2)))

    return sorted(levels, key=lambda level: level.price)


def find_cycle_hits(
    cycles: list[GannTimeCycle],
    target_dates: list[date],
    tolerance_days: int = 1,
) -> list[tuple[GannTimeCycle, date]]:
    """Find Gann cycle dates that align with target dates within tolerance."""
    hits: list[tuple[GannTimeCycle, date]] = []
    for cycle in cycles:
        for target in target_dates:
            delta = abs((cycle.target_date - target).days)
            if delta <= tolerance_days:
                hits.append((cycle, target))
    return hits


def price_time_squaring(pivot_price: float, pivot_date: date, check_date: date) -> dict:
    """
    Check if price and time are 'squared' at a given date.

    Gann taught that when price movement equals time movement (in appropriate
    units), a change of trend is likely.
    """
    days_elapsed = (check_date - pivot_date).days
    price_sqrt = sqrt(pivot_price)
    time_sqrt = sqrt(max(days_elapsed, 0))

    return {
        "days_elapsed": days_elapsed,
        "price_sqrt": round(price_sqrt, 4),
        "time_sqrt": round(time_sqrt, 4),
        "ratio": round(price_sqrt / time_sqrt, 4) if time_sqrt > 0 else None,
        "squared": abs(price_sqrt - time_sqrt) < 0.5,
    }


def add_gann_cycle_markers(df: pd.DataFrame, pivot_date: date, cycles: list[int] | None = None) -> pd.DataFrame:
    """Add boolean columns marking Gann time cycle dates on a DataFrame index."""
    cycle_events = compute_time_cycles(pivot_date, cycles)
    target_dates = {c.target_date for c in cycle_events}
    result = df.copy()
    result["gann_cycle"] = [idx.date() in target_dates for idx in result.index]
    return result
