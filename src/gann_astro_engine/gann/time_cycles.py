"""Natural and Master 144 calendar / trading-bar cycle projections."""

from __future__ import annotations

from datetime import date, timedelta

from gann_astro_engine.core.types import TimeTarget
from gann_astro_engine.gann.square_of_nine import GANN_144_DIVISIONS, _add_trading_days

NATURAL_CYCLES = (7, 14, 21, 28, 30, 45, 60, 90, 120, 144, 180, 270, 360)
MASTER_144 = (36, 72, 108, 144, 216, 288, 360, 432, 576, 720)


def project_time_cycles(
    anchor_date: date,
    max_days: int = 730,
    include_trading: bool = True,
) -> list[TimeTarget]:
    targets: list[TimeTarget] = []
    seen: set[tuple[date, str, str]] = set()

    def _add(target: date, count: int, calendar: str, source: str) -> None:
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
            )
        )

    for source, cycles in (("natural", NATURAL_CYCLES), ("master_144", MASTER_144), ("gann_144", GANN_144_DIVISIONS)):
        multiplier = 1
        while True:
            progressed = False
            for cycle in cycles:
                count = cycle * multiplier
                if count > max_days:
                    continue
                progressed = True
                _add(anchor_date + timedelta(days=count), count, "calendar", source)
                if include_trading:
                    trading_date = _add_trading_days(anchor_date, count)
                    if (trading_date - anchor_date).days <= max_days + 10:
                        _add(trading_date, count, "trading", source)
            if not progressed:
                break
            multiplier += 1

    return sorted(targets, key=lambda item: (item.target_date, item.calendar, item.source))


def cycle_dates_in_range(targets: list[TimeTarget], start: date, end: date) -> list[TimeTarget]:
    return [t for t in targets if start <= t.target_date <= end]
