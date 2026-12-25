"""Average returns by geocentric planet sign, split by 200-day regime."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from gann_astro_engine.astro.ephemeris import longitude_table

SIGNS = (
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
)


@dataclass(frozen=True)
class SignReturn:
    planet: str
    sign: str
    regime: str
    count: int
    average_return: float


def _sign(longitude: float) -> str:
    return SIGNS[int(longitude % 360.0 // 30)]


def planet_sign_returns(
    df: pd.DataFrame,
    planet: str = "Mars",
    regime: str = "bull",
) -> list[SignReturn]:
    """
    Average daily return while a planet occupies each sign.

    regime:
      bull: close above the 200-day average
      bear: close at or below the 200-day average
      all: no regime filter
    """
    if df.empty:
        return []
    start = pd.Timestamp(df.index[0]).date()
    end = pd.Timestamp(df.index[-1]).date()
    table = longitude_table(start, end)
    column = f"geo_{planet}_lon"
    if column not in table.columns:
        raise ValueError(f"No longitude column for planet {planet}")

    framed = df.copy()
    framed["return"] = framed["Close"].astype(float).pct_change()
    framed["sma200"] = framed["Close"].astype(float).rolling(200, min_periods=200).mean()
    rows: list[SignReturn] = []
    buckets: dict[str, list[float]] = {sign: [] for sign in SIGNS}

    for ts, row in framed.iloc[1:].iterrows():
        day = pd.Timestamp(ts).normalize()
        if day not in table.index or pd.isna(row["return"]) or pd.isna(row["sma200"]):
            continue
        above = float(row["Close"]) > float(row["sma200"])
        if regime == "bull" and not above:
            continue
        if regime == "bear" and above:
            continue
        sign = _sign(float(table.loc[day, column]))
        buckets[sign].append(float(row["return"]))

    for sign, values in buckets.items():
        rows.append(
            SignReturn(
                planet=planet,
                sign=sign,
                regime=regime,
                count=len(values),
                average_return=float(sum(values) / len(values)) if values else 0.0,
            )
        )
    return rows


def current_planet_sign(planet: str, when: date) -> str:
    table = longitude_table(when, when)
    return _sign(float(table.iloc[0][f"geo_{planet}_lon"]))
