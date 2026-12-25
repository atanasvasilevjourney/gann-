"""Square of Nine price and time spiral mathematics."""

from __future__ import annotations

from datetime import date, timedelta
from math import sqrt

from gann_astro_engine.core.scaling import scale_factor
from gann_astro_engine.core.types import AngleClass, SquareLevel, TimeTarget

CARDINAL_ANGLES = (90.0, 180.0, 270.0, 360.0)
DIAGONAL_ANGLES = (45.0, 135.0, 225.0, 315.0)
MINOR_ANGLES = (30.0, 60.0, 120.0, 150.0)
DEFAULT_ANGLES = CARDINAL_ANGLES + DIAGONAL_ANGLES + MINOR_ANGLES

GANN_144_DIVISIONS = (45, 72, 90, 120, 144, 180, 216, 270, 288, 360, 432, 540, 576, 720)


def classify_angle(angle_deg: float) -> AngleClass:
    wrapped = abs(angle_deg) % 360.0
    if wrapped == 0:
        wrapped = 360.0
    if any(abs(wrapped - a) < 1e-9 for a in CARDINAL_ANGLES):
        return AngleClass.CARDINAL
    if any(abs(wrapped - a) < 1e-9 for a in DIAGONAL_ANGLES):
        return AngleClass.DIAGONAL
    return AngleClass.MINOR


def project_price(
    anchor_price: float,
    angle_deg: float,
    direction: str = "up",
    scale: float | None = None,
) -> float:
    """
    Square of Nine projection:

        P(θ) = (sqrt(P0 * S) ± θ/180)^2 / S

    180° adds 1 to the root; 360° adds 2. Example: 100 → 121 at +180°, 144 at +360°.
    """
    if anchor_price <= 0:
        raise ValueError("anchor_price must be positive")
    s = scale if scale is not None else scale_factor(anchor_price)
    root = sqrt(anchor_price * s)
    delta = angle_deg / 180.0
    signed = root + delta if direction == "up" else root - delta
    if signed <= 0:
        return 0.0
    return (signed ** 2) / s


def project_price_levels(
    anchor_price: float,
    angles: list[float] | None = None,
    turns: int = 2,
    scale: float | None = None,
) -> list[SquareLevel]:
    """Project support and resistance ladders across cardinal, diagonal, and minor angles."""
    angles = list(angles) if angles is not None else list(DEFAULT_ANGLES)
    s = scale if scale is not None else scale_factor(anchor_price)
    levels: list[SquareLevel] = []
    for turn in range(turns):
        extra = turn * 360.0
        for angle in angles:
            total = extra + angle
            for direction in ("up", "down"):
                price = project_price(anchor_price, total, direction=direction, scale=s)
                if price <= 0:
                    continue
                levels.append(
                    SquareLevel(
                        anchor_price=anchor_price,
                        angle_deg=total,
                        turn=turn + 1,
                        direction=direction,  # type: ignore[arg-type]
                        price=round(price, 6),
                        angle_class=classify_angle(angle),
                        scale=s,
                    )
                )
    return sorted(levels, key=lambda level: level.price)


def _add_trading_days(start: date, days: int) -> date:
    """Advance by N weekdays (Mon-Fri)."""
    if days == 0:
        return start
    step = 1 if days > 0 else -1
    remaining = abs(days)
    current = start
    while remaining:
        current += timedelta(days=step)
        if current.weekday() < 5:
            remaining -= 1
    return current


def project_time_windows(
    anchor_date: date,
    max_days: int = 730,
    base_count: float = 1.0,
    turns: int = 8,
) -> list[TimeTarget]:
    """
    Project Square of Nine time rotations and Master/144 cycle divisions.

    Time uses the same spiral increment as price: +180° adds 1 to sqrt(count).
    """
    targets: list[TimeTarget] = []
    seen: set[tuple[date, str, str]] = set()

    def _add(target: date, count: int, calendar: str, source: str, angle: float | None) -> None:
        key = (target, calendar, source)
        if key in seen:
            return
        seen.add(key)
        targets.append(
            TimeTarget(
                anchor_date=anchor_date,
                target_date=target,
                bars_or_days=count,
                calendar=calendar,  # type: ignore[arg-type]
                source=source,
                angle_deg=angle,
            )
        )

    root = sqrt(max(base_count, 1.0))
    for turn in range(0, max(1, int(turns))):
        for angle in CARDINAL_ANGLES + DIAGONAL_ANGLES:
            total = turn * 360.0 + angle
            count = int(round((root + total / 180.0) ** 2))
            if count <= 0 or count > max_days:
                continue
            _add(anchor_date + timedelta(days=count), count, "calendar", "square_of_nine", total)
            trading_date = _add_trading_days(anchor_date, count)
            trading_elapsed = (trading_date - anchor_date).days
            if trading_elapsed <= max_days:
                _add(trading_date, count, "trading", "square_of_nine", total)

    cycle = 1
    while True:
        added = False
        for division in GANN_144_DIVISIONS:
            count = division * cycle
            if count > max_days:
                continue
            added = True
            _add(anchor_date + timedelta(days=count), count, "calendar", "gann_144", None)
            trading_date = _add_trading_days(anchor_date, count)
            if (trading_date - anchor_date).days <= max_days:
                _add(trading_date, count, "trading", "gann_144", None)
        if not added:
            break
        cycle += 1

    return sorted(targets, key=lambda item: (item.target_date, item.calendar, item.source))


def nearest_level_distance_pct(price: float, levels: list[SquareLevel]) -> tuple[SquareLevel | None, float]:
    if not levels or price <= 0:
        return None, float("inf")
    nearest = min(levels, key=lambda level: abs(level.price - price))
    pct = abs(nearest.price - price) / price * 100.0
    return nearest, pct
