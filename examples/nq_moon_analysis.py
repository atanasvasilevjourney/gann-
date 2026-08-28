"""Example: NASDAQ futures moon analysis (matches TradingView chart style)."""

from datetime import date

from gann.chart import plot_moon_chart
from gann.correlation import analyze, format_report
from gann.market import fetch_ohlcv
from gann.moon import get_moon_events
from gann.swings import detect_swings


def main() -> None:
    symbol = "NQ"
    start = date(2026, 7, 1)
    end = date(2026, 9, 1)

    print("Fetching NASDAQ 100 E-mini futures data...")
    df = fetch_ohlcv(symbol, start=start, end=end)

    print("\nRunning moon correlation analysis...")
    report = analyze(symbol, start=start, end=end, lookback=3, moon_tolerance=2)
    print(format_report(report))

    print("\nGenerating chart...")
    swings = detect_swings(df, lookback=3)
    moon_events = get_moon_events(start, end)
    plot_moon_chart(
        df,
        symbol="NASDAQ 100 E-mini (NQ)",
        moon_events=moon_events,
        swings=swings,
        output="output/nq_moon_analysis.png",
    )
    print("Chart saved to output/nq_moon_analysis.png")


if __name__ == "__main__":
    main()
