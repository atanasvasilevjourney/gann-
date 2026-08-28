# Gann — Celestial Astrology & Lunar Market Analysis

Python toolkit for analyzing how **moon phases**, **planetary aspects**, and **W.D. Gann time cycles** correlate with stock and futures market turning points.

Inspired by the observation that major swing highs and lows often align with lunar events — e.g. a **Full Moon at a market bottom** and a **New Moon at a local top** on NASDAQ 100 E-mini futures.

## Features

- **Lunar phase engine** — new moon, full moon, quarters with illumination and symbols
- **Solar & lunar eclipses** — NASA catalog + algorithmic detection (Major Solar Eclipse labels)
- **Swing point detection** — identify local highs/lows in OHLCV data
- **Moon–market correlation** — measure how often swings align with moon phases
- **Eclipse–market correlation** — detect Major Solar Eclipse at swing lows/tops
- **Gann time cycles** — 30, 45, 60, 90, 120, 180, 360-day cycle projections from pivots
- **Gann angles** — 1×1, 1×2, 2×1 fan lines from pivot points
- **Square of Nine** — harmonic support/resistance levels
- **Celestial aspects** — planetary positions and conjunction/square/trine/opposition detection
- **Chart overlays** — candlestick charts with moon phase markers (TradingView-style)

## Quick Start

```bash
pip install -e .
```

### Show today's moon phase

```bash
gann moon
```

### List moon events for a date range

```bash
gann moon --start 2026-07-01 --end 2026-09-01
```

### Analyze a symbol for moon–swing correlations

```bash
gann analyze NQ --period 6mo
gann analyze BTC --start 2024-01-01 --end 2024-06-30 --chart
gann analyze AAPL --start 2026-01-01 --end 2026-08-01 --chart
gann analyze BTC --period 1y --tolerance 2 --chart --output output/btc_moon.png
```

### Solar and lunar eclipses

```bash
gann eclipse --start 2024-01-01 --end 2024-12-31
gann eclipse --next --major
```

### Planetary positions and aspects

```bash
gann celestial
gann celestial --date 2026-08-15
```

### Gann Square of Nine levels

```bash
gann gann 29545
```

## Python API

```python
from datetime import date
from gann.correlation import analyze, format_report
from gann.chart import plot_moon_chart
from gann.market import fetch_ohlcv
from gann.moon import get_moon_events
from gann.swings import detect_swings

# Full analysis report
report = analyze("NQ", start=date(2026, 7, 1), end=date(2026, 9, 1))
print(format_report(report))

# Generate chart with moon overlays
df = fetch_ohlcv("NQ", start=date(2026, 7, 1), end=date(2026, 9, 1))
swings = detect_swings(df, lookback=3)
moon_events = get_moon_events(date(2026, 7, 1), date(2026, 9, 1))
plot_moon_chart(df, "NASDAQ 100 E-mini", moon_events, swings, output="nq_chart.png")
```

## Symbol Aliases

| Alias | Yahoo Ticker |
|-------|-------------|
| NQ, NAS100, NASDAQ | NQ=F |
| ES, SP500 | ES=F |
| SPX | ^GSPC |
| GOLD, XAUUSD | GC=F |
| BTC | BTC-USD |

## Project Structure

```
src/gann/
├── moon.py        # Lunar phase calculations
├── eclipses.py    # Solar/lunar eclipse detection (NASA catalog)
├── gann.py        # Gann time cycles, angles, square of nine
├── celestial.py   # Planetary positions and aspects
├── market.py      # Yahoo Finance data fetching
├── swings.py      # Swing high/low detection
├── correlation.py # Moon–swing correlation analysis
├── chart.py       # Chart visualization
└── cli.py         # Command-line interface
```

## How It Works

1. **Fetch** daily OHLCV data for your symbol
2. **Detect** swing highs and lows using a lookback window
3. **Calculate** moon phase events (new, full, quarters) for the same period
4. **Align** swings with moon events and eclipses within tolerance
5. **Report** statistics like "Major Solar Eclipse at swing lows: X% of lows"
6. **Overlay** moon and eclipse markers on a candlestick chart

### Gann Time Cycles

From any pivot date (major high or low), project forward by Gann's key intervals:

`7, 14, 21, 30, 45, 60, 90, 120, 144, 180, 270, 360 days`

When a projected cycle date aligns with an actual swing point, it may signal a **change of trend**.

## Example Output

```
=== Celestial Market Analysis: NQ ===
Period: 2026-07-01 → 2026-09-01
Swing points detected: 8

--- Moon Correlation Stats ---
  Full Moon at swing lows:  50.0% of lows
  New Moon at swing highs:  66.7% of highs
  Overall alignment rate:   37.5% of swings

--- Moon-Swing Alignments ---
  2026-08-01  LOW  @ 27,250.00  🌕 Full Moon (±1d)  — Full Moon at swing LOW
  2026-08-23  HIGH @ 30,350.00  🌑 New Moon (±0d)   — New Moon at swing HIGH

--- Eclipse-Swing Alignments ---
  2024-04-08  LOW  @ 61,500.00  Major Solar Eclipse (±2d)  — Major Solar Eclipse at swing LOW
```

## Disclaimer

This tool is for **research and educational purposes**. Lunar and Gann correlations are observational patterns, not guaranteed predictive signals. Always combine with proper risk management.

## License

MIT
