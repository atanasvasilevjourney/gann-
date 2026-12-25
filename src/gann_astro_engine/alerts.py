"""Intraday timing alerts for indices, gold, and FX."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from gann_astro_engine.astro.degree_price import planetary_degree_levels
from gann_astro_engine.astro.timing import conjunction_clusters, moon_mars_oppositions
from gann_astro_engine.confluence.regime_filter import confirm_bar
from gann_astro_engine.core.types import ConfirmationStatus
from gann_astro_engine.data.market_loader import load_ohlcv

DEFAULT_SYMBOLS = ("US100", "US500", "GOLD", "EURUSD", "GBPUSD", "AUDUSD", "USDCAD")


@dataclass(frozen=True)
class Alert:
    symbol: str
    when: str
    kind: str
    message: str
    price: float | None = None
    level: float | None = None
    confirmation: str = "NOT_APPLICABLE"


def _near_level(price: float, level: float, tolerance_pct: float) -> bool:
    if price == 0:
        return False
    return abs(price - level) / abs(price) * 100.0 <= tolerance_pct


def build_alerts(
    symbols: tuple[str, ...] = DEFAULT_SYMBOLS,
    interval: str = "15m",
    lookback_days: int = 5,
    horizon_days: int = 3,
    level_tolerance_pct: float = 0.05,
    as_of: date | None = None,
) -> list[Alert]:
    as_of = as_of or date.today()
    start = as_of - timedelta(days=lookback_days)
    end = as_of + timedelta(days=horizon_days)
    clusters = conjunction_clusters(as_of, end, orb=1.0, min_cluster=1)
    moon_mars = moon_mars_oppositions(as_of, end, orb=6.0)
    alerts: list[Alert] = []

    for event in clusters + moon_mars:
        alerts.append(
            Alert(
                symbol="*",
                when=event.date.isoformat(),
                kind=event.kind,
                message=event.detail,
            )
        )

    for symbol in symbols:
        try:
            df = load_ohlcv(symbol, start=start, end=as_of, interval=interval)
        except Exception as exc:
            alerts.append(
                Alert(
                    symbol=symbol,
                    when=as_of.isoformat(),
                    kind="data_error",
                    message=str(exc),
                )
            )
            continue
        last_price = float(df["Close"].iloc[-1])
        last_time = df.index[-1].isoformat()
        status, confirm_reasons = confirm_bar(df, len(df) - 1)
        confirmation = status.value if isinstance(status, ConfirmationStatus) else str(status)
        levels = planetary_degree_levels(as_of, last_price, frame="geocentric")
        touched = [level for level in levels if _near_level(last_price, level.price, level_tolerance_pct)]
        if touched:
            for level in touched[:6]:
                suffix = "confirmed: " + "; ".join(confirm_reasons) if confirm_reasons else "unconfirmed: wait for price reaction"
                alerts.append(
                    Alert(
                        symbol=symbol,
                        when=last_time,
                        kind="degree_price_touch",
                        message=f"{level.body} {level.longitude:.2f}° maps to {level.price:.4f}; {suffix}",
                        price=last_price,
                        level=level.price,
                        confirmation=confirmation,
                    )
                )
        else:
            nearest = min(levels, key=lambda item: abs(item.price - last_price)) if levels else None
            if nearest:
                alerts.append(
                    Alert(
                        symbol=symbol,
                        when=last_time,
                        kind="nearest_degree_price",
                        message=f"nearest {nearest.body} level {nearest.price:.4f}",
                        price=last_price,
                        level=nearest.price,
                    )
                )

        # A fresh expansion/consolidation handoff is an attention window, not a trade.
        if len(df) >= 20:
            recent = df["Close"].iloc[-8:]
            prior = df["Close"].iloc[-20:-8]
            recent_range = float(recent.max() - recent.min())
            prior_range = float(prior.max() - prior.min())
            if prior_range > 0 and recent_range < 0.45 * prior_range:
                alerts.append(
                    Alert(
                        symbol=symbol,
                        when=last_time,
                        kind="consolidation_after_expansion",
                        message="recent range compressed after a wider move; watch the next time window",
                        price=last_price,
                    )
                )

    alerts.sort(key=lambda item: (item.when, item.symbol, item.kind))
    return alerts


def write_alerts(alerts: list[Alert], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "disclaimer": "Educational timing windows only. Not financial advice. Wait for price confirmation.",
        "alerts": [asdict(item) for item in alerts],
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out
