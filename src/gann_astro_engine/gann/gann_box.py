"""Gann Box eighth/third harmonic grids and square-out detection."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from gann_astro_engine.core.types import GannBoxGrid, SquareOut

EIGHTHS = (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)
THIRDS = (1.0 / 3.0, 2.0 / 3.0)


def _fraction_label(value: float) -> str:
    mapping = {
        0.125: "1/8",
        0.25: "2/8",
        0.3333333333333333: "1/3",
        0.375: "3/8",
        0.5: "4/8",
        0.625: "5/8",
        0.6666666666666666: "2/3",
        0.75: "6/8",
        0.875: "7/8",
        1.0: "8/8",
    }
    for key, label in mapping.items():
        if abs(value - key) < 1e-9:
            return label
    return f"{value:.4f}"


def _as_date(value) -> date:
    return pd.Timestamp(value).date()


def build_gann_box(
    t1: date,
    p1: float,
    t2: date,
    p2: float,
    extension_cycle: int = 0,
) -> GannBoxGrid:
    """Anchor a box to a swing vector and optionally extend it forward."""
    if t2 < t1:
        t1, t2 = t2, t1
        p1, p2 = p2, p1

    delta_days = (t2 - t1).days
    delta_price = p2 - p1
    origin_t = t1 + timedelta(days=delta_days * extension_cycle)
    origin_p = p1 + delta_price * extension_cycle

    fractions = list(EIGHTHS) + list(THIRDS)
    price_levels = {_fraction_label(frac): origin_p + frac * delta_price for frac in fractions}
    price_levels["0"] = origin_p

    time_levels: dict[str, date] = {"0": origin_t}
    for frac in fractions:
        offset = int(round(frac * delta_days))
        time_levels[_fraction_label(frac)] = origin_t + timedelta(days=offset)

    return GannBoxGrid(
        t1=origin_t,
        t2=origin_t + timedelta(days=delta_days),
        p1=origin_p,
        p2=origin_p + delta_price,
        price_levels=price_levels,
        time_levels=time_levels,
        extension_cycle=extension_cycle,
    )


def project_boxes(
    t1: date,
    p1: float,
    t2: date,
    p2: float,
    extension_cycles: int = 2,
) -> list[GannBoxGrid]:
    return [build_gann_box(t1, p1, t2, p2, extension_cycle=cycle) for cycle in range(extension_cycles + 1)]


def detect_square_outs(
    df: pd.DataFrame,
    box: GannBoxGrid,
    bar_tolerance: int = 1,
    price_tolerance_pct: float = 0.35,
) -> list[SquareOut]:
    """Flag bars that touch a price harmonic within ±1 bar of a time division."""
    hits: list[SquareOut] = []
    dates = [_as_date(idx) for idx in df.index]

    time_items = list(box.time_levels.items())
    price_items = [(k, v) for k, v in box.price_levels.items() if k != "0"]

    for i, bar_date in enumerate(dates):
        high = float(df["High"].iloc[i])
        low = float(df["Low"].iloc[i])
        close = float(df["Close"].iloc[i])
        for t_label, t_date in time_items:
            if abs((bar_date - t_date).days) > bar_tolerance:
                continue
            for p_label, p_level in price_items:
                band = max(abs(p_level) * price_tolerance_pct / 100.0, 1e-9)
                if low - band <= p_level <= high + band:
                    kind = "diagonal" if t_label == p_label else "harmonic_cross"
                    hits.append(
                        SquareOut(
                            date=bar_date,
                            price=close,
                            price_fraction=p_label,
                            time_fraction=t_label,
                            kind=kind,  # type: ignore[arg-type]
                        )
                    )
    return hits


def time_division_dates(box: GannBoxGrid) -> list[date]:
    return sorted(set(box.time_levels.values()))
