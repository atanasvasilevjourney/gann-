"""Unified OHLCV loader via yfinance (equities/futures) and ccxt (crypto)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import yfinance as yf

YFINANCE_ALIASES = {
    "QQQ": "QQQ",
    "NDX": "^NDX",
    "NQ": "NQ=F",
    "SPY": "SPY",
    "SPX": "^GSPC",
    "ES": "ES=F",
    "IWM": "IWM",
    "RUT": "^RUT",
    "RTY": "RTY=F",
    "BTC": "BTC-USD",
    "BTC-USD": "BTC-USD",
    "BTCUSD": "BTC-USD",
}

CCXT_SYMBOLS = {"BTC/USDT", "ETH/USDT", "BTC/USD"}


def _normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        raise ValueError("No OHLCV rows returned")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.title)
    required = {"Open", "High", "Low", "Close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    cols = ["Open", "High", "Low", "Close"]
    if "Volume" in df.columns:
        cols.append("Volume")
    out = df[cols].copy()
    out.index = pd.to_datetime(out.index).tz_localize(None)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out.dropna(subset=["Open", "High", "Low", "Close"])


def _load_yfinance(ticker: str, start: date | None, end: date | None, interval: str) -> pd.DataFrame:
    kwargs = {"interval": interval, "progress": False, "auto_adjust": True}
    if start or end:
        if start:
            kwargs["start"] = start.isoformat()
        if end:
            kwargs["end"] = (end + timedelta(days=1)).isoformat()
    else:
        kwargs["period"] = "5y"
    df = yf.download(ticker, **kwargs)
    return _normalize_ohlcv(df)


def _load_ccxt(symbol: str, start: date | None, end: date | None, interval: str) -> pd.DataFrame:
    import ccxt

    timeframe = {"1d": "1d", "1D": "1d", "4h": "4h", "4H": "4h", "1h": "1h"}.get(interval, "1d")
    exchange = ccxt.binance({"enableRateLimit": True})
    since_dt = datetime.combine(start or (date.today() - timedelta(days=365 * 5)), datetime.min.time(), tzinfo=timezone.utc)
    since = int(since_dt.timestamp() * 1000)
    end_dt = datetime.combine((end or date.today()) + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    end_ms = int(end_dt.timestamp() * 1000)

    rows: list[list[float]] = []
    cursor = since
    while cursor < end_ms:
        batch = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=cursor, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        last = batch[-1][0]
        if last <= cursor:
            break
        cursor = last + 1
        if len(batch) < 1000:
            break

    if not rows:
        raise ValueError(f"ccxt returned no data for {symbol}")

    df = pd.DataFrame(rows, columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], unit="ms")
    df = df.set_index("Timestamp")
    df = df[df.index < pd.Timestamp(end_dt.replace(tzinfo=None))]
    return _normalize_ohlcv(df)


def load_ohlcv(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    interval: str = "1d",
) -> pd.DataFrame:
    """Load daily or 4H OHLCV for equities, futures, or crypto pairs."""
    key = symbol.strip()
    upper = key.upper()
    if key in CCXT_SYMBOLS or "/" in key:
        try:
            return _load_ccxt(key if "/" in key else upper, start, end, interval)
        except Exception:
            # Fallback to Yahoo BTC-USD if the exchange endpoint is unavailable.
            fallback = "BTC-USD" if "BTC" in upper else upper.replace("/", "-")
            return _load_yfinance(fallback, start, end, interval)

    ticker = YFINANCE_ALIASES.get(upper, key)
    return _load_yfinance(ticker, start, end, interval)
