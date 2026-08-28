"""Example: BTC Major Solar Eclipse analysis (April 2024 rally)."""

from datetime import date

from gann.chart import plot_moon_chart
from gann.correlation import analyze, format_report
from gann.eclipses import get_eclipse_events
from gann.market import fetch_ohlcv
from gann.moon import get_moon_events
from gann.swings import detect_swings


def main() -> None:
    symbol = "BTC"
    start = date(2024, 1, 1)
    end = date(2024, 6, 30)

    print("Fetching Bitcoin data for Jan–Jun 2024...")
    df = fetch_ohlcv(symbol, start=start, end=end)

    print("\nRunning celestial correlation analysis...")
    report = analyze(symbol, start=start, end=end, lookback=5, eclipse_tolerance=5)
    print(format_report(report))

    print("\nGenerating chart with Major Solar Eclipse overlay...")
    swings = detect_swings(df, lookback=5)
    moon_events = get_moon_events(start, end)
    eclipse_events = get_eclipse_events(start, end)
    plot_moon_chart(
        df,
        symbol="Bitcoin (BTC-USD)",
        moon_events=moon_events,
        eclipse_events=eclipse_events,
        swings=swings,
        output="output/btc_solar_eclipse_2024.png",
    )
    print("Chart saved to output/btc_solar_eclipse_2024.png")


if __name__ == "__main__":
    main()
