"""Pydantic models for pivots, levels, signals, and confluence events."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class PivotKind(str, Enum):
    HIGH = "high"
    LOW = "low"


class AngleClass(str, Enum):
    CARDINAL = "CARDINAL"
    DIAGONAL = "DIAGONAL"
    MINOR = "MINOR"


class FanInteraction(str, Enum):
    SUPPORT_TEST = "SUPPORT_TEST"
    RESISTANCE_TEST = "RESISTANCE_TEST"
    ANGLE_BREAKOUT = "ANGLE_BREAKOUT"
    ANGLE_BREAKDOWN = "ANGLE_BREAKDOWN"


class ConfirmationStatus(str, Enum):
    UNCONFIRMED = "UNCONFIRMED"
    CONFIRMED = "CONFIRMED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class Pivot(BaseModel):
    index: int
    date: date
    price: float
    kind: PivotKind
    confirmed_index: int
    confirmed_date: date
    atr: float


class SquareLevel(BaseModel):
    anchor_price: float
    angle_deg: float
    turn: int
    direction: Literal["up", "down"]
    price: float
    angle_class: AngleClass
    scale: float


class TimeTarget(BaseModel):
    anchor_date: date
    target_date: date
    bars_or_days: int
    calendar: Literal["calendar", "trading"]
    source: str
    angle_deg: float | None = None


class FanRay(BaseModel):
    name: str
    ratio: float
    anchor_index: int
    anchor_price: float
    direction: Literal["up", "down"]
    unit_scale: float


class FanHit(BaseModel):
    date: date
    index: int
    ray: str
    interaction: FanInteraction
    ray_price: float
    close: float


class GannBoxGrid(BaseModel):
    t1: date
    t2: date
    p1: float
    p2: float
    price_levels: dict[str, float]
    time_levels: dict[str, date]
    extension_cycle: int = 0


class SquareOut(BaseModel):
    date: date
    price: float
    price_fraction: str
    time_fraction: str
    kind: Literal["harmonic_cross", "diagonal"]


class PlanetSnapshot(BaseModel):
    name: str
    frame: Literal["geocentric", "heliocentric"]
    longitude: float
    speed: float
    retrograde: bool


class AspectEvent(BaseModel):
    timestamp: datetime
    body_a: str
    body_b: str
    aspect: str
    angle: float
    separation: float
    orb: float
    frame: Literal["geocentric", "heliocentric"]
    exact: bool = False


class CycleEvent(BaseModel):
    timestamp: datetime
    kind: str
    body: str
    detail: str = ""


class PlanetaryPriceLine(BaseModel):
    body: str
    harmonic: int
    scale: float
    price: float
    longitude: float


class ConfluenceEvent(BaseModel):
    date: date
    symbol: str
    score: int = Field(ge=0, le=100)
    time_hit: bool = False
    astro_hit: bool = False
    square_hit: bool = False
    fan_or_planet_hit: bool = False
    multi_pivot: bool = False
    confirmation: ConfirmationStatus = ConfirmationStatus.UNCONFIRMED
    reasons: list[str] = Field(default_factory=list)
    close: float | None = None
    forward: bool = False
