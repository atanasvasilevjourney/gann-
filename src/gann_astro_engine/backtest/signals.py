"""Swing setup grading from confluence events (A+, A, B, baselines)."""

from __future__ import annotations

from enum import Enum

from gann_astro_engine.core.types import ConfirmationStatus, ConfluenceEvent, Pivot, PivotKind
from gann_astro_engine.technical.trend import TrendSnapshot


class SignalGrade(str, Enum):
    A_PLUS = "A+"
    A = "A"
    B = "B"
    UNCONFIRMED_HIGH = "unconfirmed_high"
    BELOW_THRESHOLD = "below_threshold"


def latest_known_pivot(pivots: list[Pivot]) -> Pivot | None:
    return pivots[-1] if pivots else None


def trade_direction_from_pivot(pivot: Pivot | None) -> str | None:
    """Reversal swing: long after confirmed low, short after confirmed high."""
    if pivot is None:
        return None
    if pivot.kind == PivotKind.LOW:
        return "long"
    return "short"


def regime_allows(direction: str, trend: TrendSnapshot) -> bool:
    """200-day regime and MA slope context — not a hard trend filter for B setups."""
    if direction == "long":
        return trend.above_sma200 or trend.regime in ("mixed", "trend_up")
    return (not trend.above_sma200) or trend.regime in ("mixed", "trend_down")


def classify_setup(
    event: ConfluenceEvent,
    *,
    known_pivots: list[Pivot],
    trend: TrendSnapshot,
    min_score_a: int = 65,
    min_score_a_plus: int = 75,
) -> tuple[SignalGrade, str | None]:
    """
    Map a walk-forward confluence row to a tradable grade and direction.

    A+: score >= 75, confirmed, time + astro layers, price structure layer,
        and direction aligned with 200-day regime.
    A: score >= 65 and confirmed.
    B: score >= 50 with at least one structural layer.
    unconfirmed_high: score >= 65 but not confirmed (comparison bucket).
    """
    direction = trade_direction_from_pivot(latest_known_pivot(known_pivots))
    if event.score < 50:
        return SignalGrade.BELOW_THRESHOLD, direction

    price_layer = event.square_hit or event.fan_or_planet_hit
    core_layers = event.time_hit and event.astro_hit

    if event.score >= min_score_a and event.confirmation != ConfirmationStatus.CONFIRMED:
        return SignalGrade.UNCONFIRMED_HIGH, direction

    if (
        event.score >= min_score_a_plus
        and event.confirmation == ConfirmationStatus.CONFIRMED
        and core_layers
        and price_layer
        and direction is not None
        and regime_allows(direction, trend)
    ):
        return SignalGrade.A_PLUS, direction

    if event.score >= min_score_a and event.confirmation == ConfirmationStatus.CONFIRMED:
        return SignalGrade.A, direction

    if event.score >= 50 and (event.time_hit or event.astro_hit or price_layer):
        return SignalGrade.B, direction

    return SignalGrade.BELOW_THRESHOLD, direction