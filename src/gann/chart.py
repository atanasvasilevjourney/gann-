"""Chart visualization with moon phase and Gann overlays."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import pandas as pd
from matplotlib.lines import Line2D

from gann.eclipses import EclipseEvent, get_eclipse_events
from gann.gann import GannAngleLine, compute_gann_angles
from gann.moon import MoonEvent, MoonPhase, get_moon_events
from gann.swings import SwingPoint, detect_swings

PHASE_COLORS = {
    MoonPhase.NEW: "#e74c3c",
    MoonPhase.FULL: "#2ecc71",
    MoonPhase.FIRST_QUARTER: "#3498db",
    MoonPhase.LAST_QUARTER: "#9b59b6",
}


PHASE_SHORT = {
    MoonPhase.NEW: "NM",
    MoonPhase.FULL: "FM",
    MoonPhase.FIRST_QUARTER: "1Q",
    MoonPhase.LAST_QUARTER: "3Q",
}


ECLIPSE_COLORS = {
    "solar": "#f39c12",
    "lunar": "#8e44ad",
}


def _plot_candlesticks(ax, df: pd.DataFrame) -> None:
    """Draw simple candlestick chart."""
    dates = mdates.date2num(df.index.to_pydatetime())
    width = 0.6

    for i, (idx, row) in enumerate(df.iterrows()):
        color = "#00bcd4" if row["Close"] >= row["Open"] else "#212121"
        ax.plot([dates[i], dates[i]], [row["Low"], row["High"]], color=color, linewidth=0.8)
        ax.add_patch(
            mpatches.Rectangle(
                (dates[i] - width / 2, min(row["Open"], row["Close"])),
                width,
                abs(row["Close"] - row["Open"]),
                facecolor=color,
                edgecolor=color,
            )
        )


def plot_moon_chart(
    df: pd.DataFrame,
    symbol: str,
    moon_events: list[MoonEvent] | None = None,
    eclipse_events: list[EclipseEvent] | None = None,
    swings: list[SwingPoint] | None = None,
    gann_lines: list[GannAngleLine] | None = None,
    title: str | None = None,
    output: str | Path | None = None,
    show: bool = False,
) -> plt.Figure:
    """
    Plot candlestick chart with moon phase markers and optional Gann overlays.

    Replicates the style from TradingView moon analysis charts:
    - Full moon markers at swing lows (green)
    - New moon markers at swing highs (red)
    """
    fig, ax = plt.subplots(figsize=(14, 7), facecolor="#ffffff")
    ax.set_facecolor("#ffffff")

    _plot_candlesticks(ax, df)

    start = df.index[0].date()
    end = df.index[-1].date()
    moon_events = moon_events or get_moon_events(start, end)
    eclipse_events = eclipse_events if eclipse_events is not None else get_eclipse_events(start, end)
    swings = swings or detect_swings(df)

    swing_by_date = {s.date: s for s in swings}
    date_nums = mdates.date2num(df.index.to_pydatetime())
    date_map = {idx.date(): date_nums[i] for i, idx in enumerate(df.index)}

    y_min, y_max = df["Low"].min(), df["High"].max()
    y_range = y_max - y_min

    for event in moon_events:
        if event.date not in date_map:
            continue

        x = date_map[event.date]
        color = PHASE_COLORS.get(event.phase, "#888888")

        nearby_swing = swing_by_date.get(event.date)
        if nearby_swing:
            y = nearby_swing.price
            marker = "v" if nearby_swing.kind == "high" else "^"
            ax.plot(x, y, marker=marker, markersize=12, color=color, zorder=5)
            offset = y_range * 0.04 * (1 if nearby_swing.kind == "low" else -1)
            short = PHASE_SHORT.get(event.phase, event.phase.value[:2].upper())
            ax.annotate(
                f"{short} {event.label}",
                (x, y + offset),
                ha="center",
                fontsize=9,
                fontweight="bold",
                color=color,
            )
        else:
            ax.axvline(x=x, color=color, alpha=0.3, linestyle="--", linewidth=1)

    for eclipse in eclipse_events:
        if eclipse.date not in date_map:
            continue

        x = date_map[eclipse.date]
        color = ECLIPSE_COLORS.get(eclipse.kind.value, "#f39c12")
        nearby_swing = swing_by_date.get(eclipse.date)

        if not nearby_swing:
            for swing in swings:
                if abs((swing.date - eclipse.date).days) <= 3:
                    nearby_swing = swing
                    break

        if nearby_swing:
            y = nearby_swing.price
            marker = "v" if nearby_swing.kind == "high" else "^"
            ax.plot(x, y, marker=marker, markersize=14, color=color, zorder=6, markeredgecolor="white", markeredgewidth=1)
            offset = y_range * 0.06 * (1 if nearby_swing.kind == "low" else -1)
            ax.annotate(
                eclipse.label,
                (x, y + offset),
                ha="center",
                fontsize=9,
                fontweight="bold",
                color=color,
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor=color, alpha=0.9),
            )
        else:
            ax.axvline(x=x, color=color, alpha=0.5, linestyle="-", linewidth=1.5)
            ax.annotate(
                eclipse.label,
                (x, y_min + y_range * 0.02),
                ha="center",
                fontsize=8,
                color=color,
                rotation=90,
            )

    if gann_lines:
        for line in gann_lines:
            line_dates = mdates.date2num([d for d in line.dates])
            ax.plot(line_dates, line.prices, linestyle="--", linewidth=0.8, alpha=0.6, label=f"Gann {line.name}")

    ax.set_title(title or f"{symbol} — Lunar Phase & Gann Analysis", fontsize=14, fontweight="bold")
    ax.set_ylabel("Price")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
    fig.autofmt_xdate()

    legend_elements = [
        Line2D([0], [0], marker="^", color="w", markerfacecolor="#2ecc71", markersize=10, label="Full Moon at Low"),
        Line2D([0], [0], marker="v", color="w", markerfacecolor="#e74c3c", markersize=10, label="New Moon at High"),
        Line2D([0], [0], marker="^", color="w", markerfacecolor="#f39c12", markersize=10, label="Solar Eclipse"),
        Line2D([0], [0], color="#00bcd4", linewidth=2, label="Bullish"),
        Line2D([0], [0], color="#212121", linewidth=2, label="Bearish"),
    ]
    ax.legend(handles=legend_elements, loc="upper left", fontsize=8)
    ax.grid(True, alpha=0.2)

    plt.tight_layout()

    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=150, bbox_inches="tight")

    if show:
        plt.show()

    return fig
