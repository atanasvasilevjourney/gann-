"""Gann fan ray projections and bar interaction detection."""

from __future__ import annotations

from typing import Literal

import pandas as pd

from gann_astro_engine.core.scaling import atr
from gann_astro_engine.core.types import FanHit, FanInteraction, FanRay

FAN_RATIOS: dict[str, float] = {
    "8x1": 8.0,
    "4x1": 4.0,
    "3x1": 3.0,
    "2x1": 2.0,
    "1x1": 1.0,
    "1x2": 0.5,
    "1x3": 1.0 / 3.0,
    "1x4": 0.25,
    "1x8": 0.125,
}


def project_rays(
    anchor_index: int,
    anchor_price: float,
    direction: Literal["up", "down"],
    unit_scale: float,
    ratios: dict[str, float] | None = None,
) -> list[FanRay]:
    ratios = ratios or FAN_RATIOS
    return [
        FanRay(
            name=name,
            ratio=ratio,
            anchor_index=anchor_index,
            anchor_price=anchor_price,
            direction=direction,
            unit_scale=unit_scale,
        )
        for name, ratio in ratios.items()
    ]


def ray_price(ray: FanRay, bar_index: int) -> float:
    """P(t) = P0 ± m * U * (t - t0)."""
    dt = bar_index - ray.anchor_index
    signed = 1.0 if ray.direction == "up" else -1.0
    return ray.anchor_price + signed * ray.ratio * ray.unit_scale * dt


def ray_series(ray: FanRay, n_bars: int) -> list[float]:
    return [ray_price(ray, i) for i in range(n_bars)]


def detect_fan_interactions(
    df: pd.DataFrame,
    rays: list[FanRay],
    atr_period: int = 14,
    confirm_atr: float = 0.25,
) -> list[FanHit]:
    """
    Detect tests and confirmed breaks of fan rays.

    A breakout/breakdown requires a close beyond the ray by 0.25 * ATR.
    """
    if df.empty or not rays:
        return []

    atr_series = atr(df, period=atr_period)
    hits: list[FanHit] = []
    dates = [pd.Timestamp(idx).date() for idx in df.index]

    for ray in rays:
        prev_close_side: int | None = None
        for i in range(max(ray.anchor_index, 0), len(df)):
            price = ray_price(ray, i)
            high = float(df["High"].iloc[i])
            low = float(df["Low"].iloc[i])
            close = float(df["Close"].iloc[i])
            bar_atr = float(atr_series.iloc[i]) if pd.notna(atr_series.iloc[i]) else 0.0
            buffer = confirm_atr * max(bar_atr, 1e-9)
            touched = low <= price <= high
            close_side = 1 if close > price else -1 if close < price else 0

            interaction: FanInteraction | None = None
            if touched:
                interaction = (
                    FanInteraction.SUPPORT_TEST
                    if ray.direction == "up"
                    else FanInteraction.RESISTANCE_TEST
                )

            if prev_close_side is not None and close_side != 0 and prev_close_side != 0:
                if prev_close_side < 0 and close > price + buffer:
                    interaction = FanInteraction.ANGLE_BREAKOUT
                elif prev_close_side > 0 and close < price - buffer:
                    interaction = FanInteraction.ANGLE_BREAKDOWN

            if interaction is not None:
                hits.append(
                    FanHit(
                        date=dates[i],
                        index=i,
                        ray=ray.name,
                        interaction=interaction,
                        ray_price=price,
                        close=close,
                    )
                )
            if close_side != 0:
                prev_close_side = close_side

    return hits


def nearest_ray_distance(
    rays: list[FanRay],
    bar_index: int,
    price: float,
) -> tuple[FanRay | None, float]:
    if not rays:
        return None, float("inf")
    best = min(rays, key=lambda ray: abs(ray_price(ray, bar_index) - price))
    return best, abs(ray_price(best, bar_index) - price)
