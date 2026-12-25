"""Interactive Plotly charts with Gann and planetary overlays."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from gann_astro_engine.astro.cycles import detect_cycle_events
from gann_astro_engine.astro.ephemeris import longitude_table, snapshot
from gann_astro_engine.astro.price_lines import planetary_price_lines
from gann_astro_engine.core.pivots import detect_pivots
from gann_astro_engine.core.scaling import compute_unit_scale
from gann_astro_engine.core.types import ConfluenceEvent, CycleEvent, Pivot, PivotKind
from gann_astro_engine.gann.gann_box import project_boxes
from gann_astro_engine.gann.gann_fan import project_rays, ray_price
from gann_astro_engine.gann.square_of_nine import project_price_levels

FAN_COLORS = {
    "8x1": "#7f8c8d",
    "4x1": "#95a5a6",
    "3x1": "#34495e",
    "2x1": "#2980b9",
    "1x1": "#c0392b",
    "1x2": "#16a085",
    "1x3": "#27ae60",
    "1x4": "#8e44ad",
    "1x8": "#bdc3c7",
}

CYCLE_MARKERS = {
    "new_moon": ("New Moon", "#2c3e50"),
    "full_moon": ("Full Moon", "#f1c40f"),
    "solar_eclipse": ("Solar Eclipse", "#e67e22"),
    "solar_eclipse_partial": ("Partial Solar Eclipse", "#e67e22"),
    "lunar_eclipse": ("Lunar Eclipse", "#8e44ad"),
    "lunar_eclipse_partial": ("Partial Lunar Eclipse", "#9b59b6"),
}


def _bar_index_for_date(df: pd.DataFrame, target: date) -> int | None:
    dates = [pd.Timestamp(idx).date() for idx in df.index]
    for i, day in enumerate(dates):
        if day >= target:
            return i
    return None


def build_chart(
    symbol: str,
    df: pd.DataFrame,
    pivots: list[Pivot] | None = None,
    events: list[ConfluenceEvent] | None = None,
    cycles: list[CycleEvent] | None = None,
    score_threshold: int = 65,
) -> go.Figure:
    """Build a candlestick figure with Gann and astro overlays."""
    if df.empty:
        raise ValueError("cannot chart an empty OHLCV frame")

    pivots = pivots if pivots is not None else detect_pivots(df)
    start = pd.Timestamp(df.index[0]).date()
    end = pd.Timestamp(df.index[-1]).date()
    if cycles is None:
        table = longitude_table(start, end)
        cycles = detect_cycle_events(table=table)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.78, 0.22],
        subplot_titles=(f"{symbol} — Gann / planetary overlays", "Confluence score"),
    )

    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["Open"],
            high=df["High"],
            low=df["Low"],
            close=df["Close"],
            name="OHLC",
            increasing_line_color="#1abc9c",
            decreasing_line_color="#2c3e50",
        ),
        row=1,
        col=1,
    )

    last_close = float(df["Close"].iloc[-1])
    y_min = float(df["Low"].min())
    y_max = float(df["High"].max())
    y_pad = max((y_max - y_min) * 0.06, 1e-6)
    visible_low = y_min - y_pad
    visible_high = y_max + y_pad

    def _in_view(price: float) -> bool:
        return visible_low <= price <= visible_high

    if pivots:
        anchor = pivots[-1]
        anchor_idx = min(anchor.index, len(df) - 1)
        unit = compute_unit_scale(
            df,
            mode="swing_velocity",
            anchor_index=anchor_idx,
            other_index=len(df) - 1,
        )
        direction = "up" if anchor.kind == PivotKind.LOW else "down"
        rays = project_rays(anchor_idx, anchor.price, direction, unit)
        x_fan = df.index[anchor_idx:]
        visible_fans = {"2x1", "1x1", "1x2", "1x4"}
        for ray in rays:
            if ray.name not in visible_fans:
                continue
            prices = [ray_price(ray, i) for i in range(anchor_idx, len(df))]
            fig.add_trace(
                go.Scatter(
                    x=x_fan,
                    y=prices,
                    mode="lines",
                    name=f"Fan {ray.name}",
                    line=dict(color=FAN_COLORS.get(ray.name, "#7f8c8d"), width=2.4 if ray.name == "1x1" else 1.2),
                    opacity=0.95 if ray.name == "1x1" else 0.7,
                ),
                row=1,
                col=1,
            )

        levels = [
            level
            for level in project_price_levels(anchor.price, turns=2)
            if level.angle_class.value in {"CARDINAL", "DIAGONAL"} and _in_view(level.price)
        ]
        levels = sorted(levels, key=lambda level: abs(level.price - last_close))[:5]
        drawn = 0
        for level in levels:
            fig.add_hline(
                y=level.price,
                line_dash="dot",
                line_color="#3498db" if level.angle_class.value == "CARDINAL" else "#9b59b6",
                opacity=0.45,
                annotation_text=f"So9 {level.angle_deg:.0f}°",
                annotation_position="right",
                row=1,
                col=1,
            )
            drawn += 1
            if drawn >= 8:
                break

    if len(pivots) >= 2:
        a, b = pivots[-2], pivots[-1]
        box = project_boxes(a.date, a.price, b.date, b.price, extension_cycles=1)[0]
        for label in ("0", "4/8", "8/8", "1/3", "2/3"):
            price = box.price_levels.get(label)
            if price is None or not _in_view(price):
                continue
            fig.add_hline(
                y=price,
                line_dash="dash",
                line_color="#7f8c8d",
                opacity=0.35,
                annotation_text=f"Box {label}",
                annotation_position="left",
                row=1,
                col=1,
            )
        for label, when in box.time_levels.items():
            if label not in {"4/8", "8/8", "1/3", "2/3"}:
                continue
            fig.add_vline(x=pd.Timestamp(when), line_dash="dot", line_color="#95a5a6", opacity=0.4, row=1, col=1)

    snap = snapshot(end)
    planet_lines = [
        line
        for line in planetary_price_lines(
            {k: v for k, v in snap["geocentric"].items() if k in {"Sun", "Jupiter", "Saturn", "Mars"}},
            last_close,
            bracket_pct=18.0,
        )
        if _in_view(line.price)
    ]
    planet_lines = sorted(planet_lines, key=lambda line: abs(line.price - last_close))[:4]
    for line in planet_lines:
        fig.add_hline(
            y=line.price,
            line_dash="solid",
            line_color="#d35400",
            opacity=0.25,
            annotation_text=f"{line.body} k={line.harmonic}",
            annotation_position="right",
            row=1,
            col=1,
        )

    for cycle in cycles:
        day = cycle.timestamp.date()
        if day < start or day > end or cycle.kind not in CYCLE_MARKERS:
            continue
        label, color = CYCLE_MARKERS[cycle.kind]
        is_eclipse = "eclipse" in cycle.kind
        fig.add_vline(
            x=pd.Timestamp(day),
            line_color=color,
            opacity=0.55 if is_eclipse else 0.18,
            row=1,
            col=1,
        )
        idx = _bar_index_for_date(df, day)
        if idx is None:
            continue
        at_low = is_eclipse or cycle.kind == "full_moon"
        price = float(df["Low"].iloc[idx]) if at_low else float(df["High"].iloc[idx])
        fig.add_trace(
            go.Scatter(
                x=[df.index[idx]],
                y=[price],
                mode="markers+text" if is_eclipse else "markers",
                text=[label] if is_eclipse else None,
                textposition="bottom center" if at_low else "top center",
                marker=dict(size=11 if is_eclipse else 7, color=color, symbol="diamond" if is_eclipse else "circle"),
                name=label,
                hovertext=[label],
                showlegend=False,
            ),
            row=1,
            col=1,
        )

    if events:
        scored = [e for e in events if e.close is not None]
        if scored:
            fig.add_trace(
                go.Scatter(
                    x=[pd.Timestamp(e.date) for e in scored],
                    y=[e.score for e in scored],
                    mode="lines",
                    name="Confluence",
                    line=dict(color="#2c3e50", width=1.5),
                ),
                row=2,
                col=1,
            )
            hot = [e for e in scored if e.score >= score_threshold]
            if hot:
                fig.add_trace(
                    go.Scatter(
                        x=[pd.Timestamp(e.date) for e in hot],
                        y=[e.close for e in hot],
                        mode="markers",
                        name=f"Score ≥ {score_threshold}",
                        marker=dict(size=8, color="#e74c3c", symbol="diamond"),
                    ),
                    row=1,
                    col=1,
                )

    fig.update_layout(
        template="plotly_white",
        height=860,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        xaxis_rangeslider_visible=False,
        margin=dict(l=50, r=80, t=70, b=40),
        hovermode="x unified",
    )
    fig.update_yaxes(title_text="Price", range=[visible_low, visible_high], row=1, col=1)
    fig.update_yaxes(title_text="Score", range=[0, 100], row=2, col=1)
    return fig


def write_chart(fig: go.Figure, output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(path, include_plotlyjs="cdn", full_html=True)
    return path
