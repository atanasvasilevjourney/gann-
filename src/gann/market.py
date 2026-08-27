"""Market data fetching via Yahoo Finance."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import yfinance as yf

# Common symbol aliases for futures and indices
SYMBOL_ALIASES = {
    "NQ": "NQ=F",
    "NAS100": "NQ=F",
    "NASDAQ": "NQ=F",
    "ES": "ES=F",
    "SP500": "ES=F",
    "SPX": "^GSPC",
    "DJI": "^DJI",
    "GOLD": "GC=F",
    "XAUUSD": "GC=F",
    "BTC": "BTC-USD",
    "ETH": "ETH-USD",
}

INTERVAL_MAP = {
    "1d": "1d",
    "1D": "1d",
    "daily": "1d",
    "1h": "1h",
    "1H": "1h",
    "hourly": "1h",
    "1wk": "1wk",
    "weekly": "1wk",
}


def resolve_symbol(symbol: str) -> str:
    """Resolve common aliases to Yahoo Finance tickers."""
    key = symbol.strip().upper()
    return SYMBOL_ALIASES.get(key, symbol)


def fetch_ohlcv(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    period: str | None = None,
    interval: str = "1d",
) -> pd.DataFrame:
    """
    Fetch OHLCV data from Yahoo Finance.

    Provide either (start + end) or period (e.g. '6mo', '1y', '2y').
    """
    ticker = resolve_symbol(symbol)
    interval = INTERVAL_MAP.get(interval, interval)

    if period:
        df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=True)
    else:
        if start is None:
            start = date.today() - timedelta(days=365)
        if end is None:
            end = date.today()
        df = yf.download(
            ticker,
            start=start.isoformat(),
            end=(end + timedelta(days=1)).isoformat(),
            interval=interval,
            progress=False,
            auto_adjust=True,
        )

    if df.empty:
        raise ValueError(f"No data returned for symbol '{symbol}' (resolved: '{ticker}')")

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df.index = pd.to_datetime(df.index)
    df = df.rename(columns=str.title)
    required = {"Open", "High", "Low", "Close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns {missing} for {ticker}")

    return df[["Open", "High", "Low", "Close"] + (["Volume"] if "Volume" in df.columns else [])]
