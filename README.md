# gann_astro_engine

Quantitative research engine for **W.D. Gann geometry** and **financial astrology**.

The package maps time and price with Square of Nine spirals, Gann Fans, Gann Boxes, and Master 144 cycles, then overlays NASA JPL planetary longitudes, aspect harmonics, stations, ingresses, lunations, and eclipses. High scores mark **volatility windows**. They are not trade entries until price confirms.

This is a research tool. It is not investment advice.

## What it computes

- Non-repainting swing anchors (ATR filter + fractal confirmation)
- Price-to-bar unit scale `U` from ATR, swing velocity, or planetary-degree ratios
- Square of Nine price ladders: `P(θ) = (√(P0·S) ± θ/180)² / S`
- Square of Nine and 45/72/90/144/180/360-day time targets
- Gann Fan rays from 8x1 through 1x8, plus break/retest detection
- Gann Box eighths and thirds, including forward extensions
- Geocentric and heliocentric ecliptic longitudes via Skyfield `de440s.bsp`
- Aspects at 0/45/60/90/120/135/180 with inner/outer orbs
- Planetary price lines `P = S · (λ + 360k)` and composite averages
- Confluence score 0–100 and a separate price-confirmation flag
- Event study of forward 3/5/10-day realized volatility versus a random baseline
- Walk-forward swing backtest for A+/A/B setups with fixed-fractional risk, stops, and saved JSON/Markdown reports
- Interactive Plotly charts with fans, boxes, Square of Nine, planetary lines, moon/eclipse markers, and confluence scores
- Daily, weekly, and 4H/1H bar intervals
- Geometric time windows from a normalized swing: `C = √(Tn² + Pn²)`, then `C ×` reference time unit
- Planetary vibration repeats: the pair angle at a swing, then later dates when that angle returns
- Ascendant milestones at 0/45/90/180/270/360° from a reference time and location
- Ellipse arc-length windows at 90/180/270/360° from major and minor time diameters
- Degree-to-price levels around a reference swing
- Conjunction clusters and Moon-Mars opposition dates
- Intraday alerts for indices, gold, and FX, tagged confirmed or unconfirmed
- Hourly Moon conjunction and Moon-Mars scans, so same-day hits are not missed
- Degree-price modes: block, harmonic, and points-per-degree, plus a calibration helper
- Event studies for confluence, conjunction clusters, and Moon-Mars windows
- SMA 10/20/50/100/200/325 slope count, MACD cross, and 200-day regime
- Daily through yearly floor pivots, including half-year levels
- Weekday returns and geocentric planet-sign returns split by bull/bear regime
- Local terminal with a cosmic chart view, live planet orrery, automated cycle briefs, Gann cycles, Square of Nine, geometric projections, and price charts for indices, commodities, FX, and crypto

## Install

```bash
pip install -e ".[dev]"
```

The first ephemeris call downloads `de440s.bsp` into `.cache/skyfield/`.

## CLI

```bash
gann-astro scan --symbols QQQ,SPY,IWM,BTC/USDT --start 2024-01-01 --forecast-end 2027-12-31
gann-astro scan --symbols BTC/USDT --interval 4h --start 2026-01-01 --forecast-end 2026-12-31
gann-astro levels --symbol BTC/USDT --anchor-price 126000 --anchor-date 2025-10-06
gann-astro chart --symbol SPY --start 2025-01-01 --interval 1d
gann-astro chart --symbol BTC/USDT --start 2026-01-01 --interval 4h
gann-astro backtest --symbol SPY --years 10 --threshold 65
gann-astro swing-backtest --symbols GOLD,US100,SPY,BTC/USDT --years 5 --grade A+
gann-astro geometry --delta-bars 38 --delta-price 52.53
gann-astro geometry --symbol NVDA --interval 1d --anchor 2026-03-30 --delta-bars 38 --delta-price 52.53
gann-astro vibration --body-a Mercury --body-b Pluto --anchor 2024-12-04 --frame heliocentric
gann-astro ascendant --when 2026-11-30T22:00 --latitude 40.7128 --longitude -74.006
gann-astro ellipse --major 31 --minor 11
gann-astro degree-price --reference 7300 --when 2026-11-05 --mode block
gann-astro calibrate --price 40080 --longitude 119.52
gann-astro alerts --symbols US100,US500,GOLD,EURUSD,AUDUSD --interval 15m
gann-astro backtest --symbol SPY --years 3 --method moon-mars
gann-astro technical --symbol SPY
gann-astro pivots --symbol SPY
gann-astro weekdays --symbol SPY
gann-astro planet-signs --symbol SPY --planet Mars --regime bull
gann-astro terminal
```

`scan` writes `reports/confluence_calendar_2027.csv` and `reports/levels.json`.

Geometric windows use the same candle unit as `--delta-bars`. A 38-bar NVIDIA swing measured on daily bars projects the first window near 26 May 2026. The same count on a 4H series lands on a different clock time. These windows say when to watch price. They do not say whether to buy or sell.

## Python API

```python
from datetime import date
from gann_astro_engine.gann.square_of_nine import project_price, project_price_levels
from gann_astro_engine.scanner import scan_symbol

assert project_price(100, 180, scale=1.0) == 121
assert project_price(100, 360, scale=1.0) == 144

_, pivots, events = scan_symbol("SPY", date(2024, 1, 1), date(2027, 12, 31))
```

## Scoring

| Layer | Points |
| --- | --- |
| Gann time cycle or Box vertical hit | +25 |
| Planetary aspect, station, ingress, or lunation | +25 |
| Square of Nine cardinal/diagonal touch | +20 |
| Gann Fan ray or planetary price line | +20 |
| Two or more independent pivot anchors | +10 |

Confirmation is separate: a daily close across the 1x1, an engulfing reversal, range expansion of at least 1.5 ATR, or a volume expansion. Time and astro windows without confirmation stay `UNCONFIRMED`.

Forward dates after the last available bar can only score time, astro, and multi-pivot layers (price overlays need a live bar). Treat those rows as calendar windows, then wait for price confirmation once the session prints.

## Tests

```bash
pytest
```

The suite checks Square of Nine identities, Gann Box fractions, solar longitude at the 2024 equinoxes and solstices, confluence bounds, and pivot confirmation lag.

## Layout

```text
config/default_config.yaml
src/gann_astro_engine/
  core/          types, scaling, pivots
  gann/          Square of Nine, fans, boxes, time cycles, geometric projections
  astro/         Skyfield ephemeris, aspects, cycles, price lines
  confluence/    scorer and regime filter
  data/          yfinance + ccxt loader
  backtest/      event study
  chart.py       Plotly overlay charts
  cli.py
tests/
```

## Disclaimer

Gann and planetary methods are observational research techniques. Cycle dates are windows of potential change, not guaranteed turning points. Always combine timing work with independent risk management.
