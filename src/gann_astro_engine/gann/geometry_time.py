"""Normalize a completed swing and project geometric time windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import atan, degrees, sqrt

import pandas as pd


DEFAULT_TIME_UNIT = 20.0
DEFAULT_PRICE_UNIT = 100.0


@dataclass(frozen=True)
class GeometricProjection:
    multiple: int
    candles: float
    rounded_candles: int
    timestamp: datetime | None = None
    bar_index: int | None = None


@dataclass(frozen=True)
class GeometricSwing:
    delta_bars: float
    delta_price: float
    time_unit: float
    price_unit: float
    normalized_time: float
    normalized_price: float
    distance: float
    angle_deg: float
    primary_candles: float
    projections: tuple[GeometricProjection, ...]


def measure_swing(
    delta_bars: float,
    delta_price: float,
    time_unit: float = DEFAULT_TIME_UNIT,
    price_unit: float = DEFAULT_PRICE_UNIT,
    multiples: int = 4,
) -> GeometricSwing:
    """
    Convert a completed swing into geometric time projections.

    Tn = ΔT / TU
    Pn = |ΔP| / PU
    C  = sqrt(Tn² + Pn²)
    θ  = atan(Pn / Tn)
    projected candles = C * TU * multiple
    """
    if delta_bars <= 0:
        raise ValueError("delta_bars must be positive")
    if time_unit <= 0 or price_unit <= 0:
        raise ValueError("reference units must be positive")
    if multiples < 1:
        raise ValueError("multiples must be at least 1")

    price_move = abs(float(delta_price))
    normalized_time = float(delta_bars) / float(time_unit)
    normalized_price = price_move / float(price_unit)
    distance = sqrt(normalized_time ** 2 + normalized_price ** 2)
    angle = degrees(atan(normalized_price / normalized_time))
    primary = distance * float(time_unit)

    projections = tuple(
        GeometricProjection(
            multiple=multiple,
            candles=primary * multiple,
            rounded_candles=int(round(primary * multiple)),
        )
        for multiple in range(1, multiples + 1)
    )
    return GeometricSwing(
        delta_bars=float(delta_bars),
        delta_price=price_move,
        time_unit=float(time_unit),
        price_unit=float(price_unit),
        normalized_time=normalized_time,
        normalized_price=normalized_price,
        distance=distance,
        angle_deg=angle,
        primary_candles=primary,
        projections=projections,
    )


def bars_between(df: pd.DataFrame, start: datetime | str, end: datetime | str) -> int:
    """Count bars from the start timestamp to the end timestamp, exclusive of start."""
    index = pd.DatetimeIndex(pd.to_datetime(df.index))
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    start_matches = index.get_indexer([start_ts], method="nearest")
    end_matches = index.get_indexer([end_ts], method="nearest")
    start_i = int(start_matches[0])
    end_i = int(end_matches[0])
    if end_i < start_i:
        start_i, end_i = end_i, start_i
    return end_i - start_i


def map_projections_to_bars(
    swing: GeometricSwing,
    df: pd.DataFrame,
    anchor_time: datetime | str,
) -> GeometricSwing:
    """Place each projected candle count onto the chart, counting from the swing start."""
    index = pd.DatetimeIndex(pd.to_datetime(df.index))
    anchor = pd.Timestamp(anchor_time)
    anchor_i = int(index.get_indexer([anchor], method="nearest")[0])
    mapped: list[GeometricProjection] = []
    for item in swing.projections:
        target_i = anchor_i + item.rounded_candles
        timestamp = None
        bar_index = None
        if 0 <= target_i < len(index):
            timestamp = index[target_i].to_pydatetime()
            bar_index = target_i
        mapped.append(
            GeometricProjection(
                multiple=item.multiple,
                candles=item.candles,
                rounded_candles=item.rounded_candles,
                timestamp=timestamp,
                bar_index=bar_index,
            )
        )
    return GeometricSwing(
        delta_bars=swing.delta_bars,
        delta_price=swing.delta_price,
        time_unit=swing.time_unit,
        price_unit=swing.price_unit,
        normalized_time=swing.normalized_time,
        normalized_price=swing.normalized_price,
        distance=swing.distance,
        angle_deg=swing.angle_deg,
        primary_candles=swing.primary_candles,
        projections=tuple(mapped),
    )
