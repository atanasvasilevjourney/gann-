"""Repeat a planetary angular separation measured at a swing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from gann_astro_engine.astro.ephemeris import angular_separation, longitude_table


@dataclass(frozen=True)
class VibrationHit:
    date: date
    separation: float
    orb: float
    frame: str
    body_a: str
    body_b: str


def pair_separation(
    body_a: str,
    body_b: str,
    when: date,
    frame: str = "heliocentric",
    table=None,
) -> float:
    table = table if table is not None else longitude_table(when, when)
    prefix = "helio_" if frame == "heliocentric" else "geo_"
    row = table.iloc[0]
    lon_a = float(row[f"{prefix}{body_a}_lon"])
    lon_b = float(row[f"{prefix}{body_b}_lon"])
    return angular_separation(lon_a, lon_b)


def find_vibration_repeats(
    body_a: str,
    body_b: str,
    anchor: date,
    start: date | None = None,
    end: date | None = None,
    frame: str = "heliocentric",
    orb: float = 0.5,
    target_separation: float | None = None,
    table=None,
) -> tuple[float, list[VibrationHit]]:
    """
    Measure the pair separation at the anchor, then find later dates
    when the same angle returns within `orb` degrees.
    """
    start = start or (anchor + timedelta(days=1))
    end = end or (anchor + timedelta(days=365))
    table = table if table is not None else longitude_table(min(anchor, start), end)
    anchor_row = table.loc[pd_timestamp(anchor)]
    prefix = "helio_" if frame == "heliocentric" else "geo_"
    measured = angular_separation(
        float(anchor_row[f"{prefix}{body_a}_lon"]),
        float(anchor_row[f"{prefix}{body_b}_lon"]),
    )
    target = measured if target_separation is None else float(target_separation)

    hits: list[VibrationHit] = []
    in_window = False
    best: VibrationHit | None = None
    for ts, row in table.loc[pd_timestamp(start) : pd_timestamp(end)].iterrows():
        sep = angular_separation(
            float(row[f"{prefix}{body_a}_lon"]),
            float(row[f"{prefix}{body_b}_lon"]),
        )
        delta = abs(sep - target)
        day = ts.date() if hasattr(ts, "date") else ts
        if delta <= orb:
            candidate = VibrationHit(
                date=day,
                separation=round(sep, 4),
                orb=round(delta, 4),
                frame=frame,
                body_a=body_a,
                body_b=body_b,
            )
            if not in_window or (best is not None and candidate.orb < best.orb):
                best = candidate
            in_window = True
        elif in_window and best is not None:
            hits.append(best)
            best = None
            in_window = False
    if in_window and best is not None:
        hits.append(best)
    return round(target, 4), hits


def pd_timestamp(value: date):
    import pandas as pd

    return pd.Timestamp(value)
