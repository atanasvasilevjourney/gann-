"""Terminal chart and timing payloads."""

import threading
from datetime import date
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from gann_astro_engine.astro.price_lines import planetary_price_lines, price_line_scale
from gann_astro_engine.terminal.brief import brief_payload
from gann_astro_engine.terminal.data import equal_house, lahiri_ayanamsa, natal_payload, sky_payload, timing_payload
from gann_astro_engine.core.types import Pivot, PivotKind
from gann_astro_engine.terminal.gann import gann_payload, select_fan_anchor
from gann_astro_engine.terminal.markets import MARKET_GROUPS, chart_from_frame, markets_payload
from gann_astro_engine.terminal.server import STATIC, TerminalHandler


def test_equal_house_starts_at_ascendant():
    assert equal_house(10.0, 10.0) == 1
    assert equal_house(40.0, 10.0) == 2
    assert equal_house(5.0, 10.0) == 12


def test_lahiri_ayanamsa_near_2026():
    value = lahiri_ayanamsa(date(2026, 1, 1))
    assert 24.0 < value < 24.5


def test_natal_and_sky_payloads():
    natal = natal_payload(zodiac="western")
    assert natal["profile"]["name"] == "John Doe"
    assert len(natal["houses"]) == 12
    assert natal["planets"]
    vedic = natal_payload(zodiac="vedic")
    assert vedic["ayanamsa"] > 20
    sky = sky_payload(date(2026, 12, 13))
    assert any(planet["name"] == "Moon" for planet in sky["planets"])
    assert "rahu" in sky["nodes"]


def test_brief_writes_a_research_note_for_each_cycle_change():
    payload = brief_payload(date(2026, 12, 13), span=21)
    assert payload["date"] == "2026-12-13"
    assert payload["current"]["title"]
    assert payload["current"]["body"]
    assert "watch" in payload["current"]["watch"].lower() or "confirm" in payload["current"]["watch"].lower()
    assert payload["changes"]
    dates = [item["date"] for item in payload["changes"]]
    assert dates == sorted(dates)
    forbidden = ("buy", "sell", "long", "short")
    for item in payload["changes"]:
        assert item["kind"]
        assert item["title"]
        assert item["text"]
        assert item["watch"]
        assert item["body"] not in {"TrueNode", "MeanNode"}
        text = " ".join((item["title"], item["text"], item["watch"])).lower()
        assert not any(word in text.split() for word in forbidden)
    assert "trade" in payload["note"].lower()


def test_gann_payload_combines_square_cycles_projections_and_astro():
    payload = gann_payload(
        date(2026, 12, 25),
        symbol="SPY",
        anchor_price=100.0,
        anchor_date=date(2026, 1, 2),
        span_days=90,
        load_market=False,
    )
    assert payload["anchor_price"] == 100.0
    assert payload["anchor_date"] == "2026-01-02"
    prices = {round(level["price"], 6) for level in payload["square_of_nine"]}
    assert 121.0 in prices
    assert 144.0 in prices
    assert payload["nearest_square"]["price"] > 0
    sources = {item["source"] for item in payload["cycles"]}
    assert "natural" in sources or "master_144" in sources or "gann_144" in sources
    assert payload["square_time"]
    assert payload["cycles"][0]["date"] <= payload["cycles"][-1]["date"]
    assert payload["combined"]
    assert all("astro" in item and "gann" in item for item in payload["combined"])
    text = " ".join(
        [payload["note"], payload["nearest_square"]["watch"]]
        + [item["watch"] for item in payload["combined"]]
    ).lower()
    assert "watch" in text or "confirm" in text
    assert not any(word in text.split() for word in ("buy", "sell", "long", "short"))


def test_market_chart_carries_square_fan_and_time_marks():
    import pandas as pd

    index = pd.bdate_range("2026-06-01", periods=90)
    close = [100 + (i % 18) - 6 + i * 0.15 for i in range(len(index))]
    frame = pd.DataFrame(
        {
            "Open": close,
            "High": [value + 1.2 for value in close],
            "Low": [value - 1.1 for value in close],
            "Close": close,
        },
        index=index,
    )
    payload = chart_from_frame("SPY", frame, date(2026, 10, 2))
    assert payload["symbol"] == "SPY"
    assert len(payload["bars"]) == 90
    assert payload["square_of_nine"]
    assert payload["fans"]
    assert len(payload["fans"][0]["points"]) > 8
    assert payload["fan_direction"] in {"up", "down"}
    assert payload["anchor_price"] > 0
    assert "watch" in payload["note"].lower() or "confirm" in payload["note"].lower()

    fx_close = [1.08 + ((i % 12) - 6) * 0.0015 for i in range(len(index))]
    fx = pd.DataFrame(
        {
            "Open": fx_close,
            "High": [value + 0.002 for value in fx_close],
            "Low": [value - 0.002 for value in fx_close],
            "Close": fx_close,
        },
        index=index,
    )
    fx_chart = chart_from_frame("EURUSD", fx, date(2026, 10, 2))
    visible = [bar["low"] for bar in fx_chart["bars"]] + [bar["high"] for bar in fx_chart["bars"]]
    inside = [
        level for level in fx_chart["square_of_nine"]
        if min(visible) <= level["price"] <= max(visible)
    ]
    assert len(inside) >= 3

    btc_close = [50000 + (i % 20) * 180 - 900 + i * 40 for i in range(len(index))]
    btc = pd.DataFrame(
        {
            "Open": btc_close,
            "High": [value + 400 for value in btc_close],
            "Low": [value - 380 for value in btc_close],
            "Close": btc_close,
        },
        index=index,
    )
    btc_chart = chart_from_frame("BTC", btc, date(2026, 10, 2))
    assert btc_chart["square_of_nine"]
    if btc_chart["geometry"]:
        assert btc_chart["geometry"]["projections"][0]["candles"] < 400
    assert fx_chart["degree_price"]
    fx_scale = price_line_scale(1.07)
    fx_lines = planetary_price_lines({"Sun": 270.0, "Jupiter": 146.0}, 1.07, scale=fx_scale, bracket_pct=18.0)
    assert fx_lines
    assert all(0.87 <= line.price <= 1.27 for line in fx_lines)
    groups = markets_payload()["groups"]
    assert set(groups) == {"indices", "commodities", "fx", "crypto"}
    assert "SPY" in MARKET_GROUPS["indices"]
    assert "US30" in MARKET_GROUPS["indices"]
    assert "NVDA" in MARKET_GROUPS["indices"]
    assert "GOLD" in MARKET_GROUPS["commodities"]
    assert "EURUSD" in MARKET_GROUPS["fx"]
    assert "BTC" in MARKET_GROUPS["crypto"]
    fan_names = {fan["name"] for fan in payload["fans"]}
    assert {"8x1", "4x1", "2x1", "1x1", "1x2", "1x4", "1x8"} <= fan_names
    assert payload["ascendant"]["milestones"]
    assert payload["ascendant"]["reference"].startswith(payload["date"])
    if payload["box"]:
        assert payload["box"]["time_levels"]["8/8"]
    if payload["geometry"]:
        assert payload["ellipse"]["projections"]
        assert payload["ellipse"]["projections"][0]["angle_deg"] == 90
        assert "vibration" in payload
        assert payload["vibration"]["pair"] == ["Mercury", "Pluto"]


def _pivot(index: int, price: float, kind: PivotKind) -> Pivot:
    stamp = date(2026, 6, 1)
    return Pivot(
        index=index,
        date=stamp,
        price=price,
        kind=kind,
        confirmed_index=index + 5,
        confirmed_date=stamp,
        atr=1.0,
    )


def test_market_reading_lists_levels_trend_score_and_confirmation():
    import pandas as pd

    index = pd.bdate_range("2025-01-02", periods=280)
    close = [3600 + (i % 24) * 4 - 40 + i * 0.4 for i in range(len(index))]
    frame = pd.DataFrame(
        {
            "Open": close,
            "High": [value + 8 for value in close],
            "Low": [value - 7 for value in close],
            "Close": close,
            "Volume": [1000 + (i % 9) * 40 for i in range(len(index))],
        },
        index=index,
    )
    payload = chart_from_frame("GOLD", frame, date(2026, 2, 2))
    reading = payload["reading"]
    assert reading["trend"]["slopes_down"] + reading["trend"]["slopes_up"] >= 1
    assert reading["upside"]
    assert reading["downside"]
    assert reading["upside"][0]["price"] > payload["last_close"]
    assert reading["downside"][0]["price"] < payload["last_close"]
    assert 0 <= reading["score"]["score"] <= 100
    assert reading["score"]["confirmation"] in {"CONFIRMED", "UNCONFIRMED", "NOT_APPLICABLE"}
    assert reading["windows"]
    assert all(item["score"] <= 60 for item in reading["windows"])
    assert "watch" in reading["note"].lower() or "confirm" in reading["note"].lower()


def test_fan_anchor_follows_the_swing_that_still_holds():
    low = _pivot(10, 100.0, PivotKind.LOW)
    high = _pivot(40, 120.0, PivotKind.HIGH)
    held = select_fan_anchor([low, high], 112.0)
    assert held is not None
    assert held[0].price == 120.0
    assert held[2] == "down"

    broken = select_fan_anchor([low, high], 128.0)
    assert broken is not None
    assert broken[0].price == 100.0
    assert broken[2] == "up"

    swing_low = _pivot(70, 90.0, PivotKind.LOW)
    broken_low = select_fan_anchor([high, swing_low], 84.0)
    assert broken_low is not None
    assert broken_low[0].price == 120.0
    assert broken_low[2] == "down"


def test_timing_payload_has_session_note():
    payload = timing_payload(date(2026, 12, 14))
    assert "09:30" in payload["session"]
    assert "trade" in payload["note"]


def test_terminal_page_and_static_assets():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "orrery" in html
    assert "Cycle brief" in html
    assert "Gann" in html
    assert "Price charts" in html
    assert "Indices" in html
    assert "Commodities" in html
    assert "FX" in html
    assert "Crypto" in html
    assert "/app.css" in html
    assert "/app.js" in html
    assert (STATIC / "app.css").is_file()
    assert (STATIC / "app.js").is_file()

    server = ThreadingHTTPServer(("127.0.0.1", 0), TerminalHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        conn = HTTPConnection(host, port, timeout=30)
        conn.request("GET", "/")
        page = conn.getresponse()
        body = page.read().decode("utf-8")
        assert page.status == 200
        assert "Astro Trading Terminal" in body

        conn.request("GET", "/app.css")
        css = conn.getresponse()
        assert css.status == 200
        assert "text/css" in css.getheader("Content-Type")
        css.read()

        conn.request("GET", "/app.js")
        script = conn.getresponse()
        assert script.status == 200
        script.read()

        conn.request("GET", "/api/brief?date=2026-12-13&span=14")
        brief = conn.getresponse()
        brief_body = brief.read().decode("utf-8")
        assert brief.status == 200
        assert "changes" in brief_body

        conn.request(
            "GET",
            "/api/gann?date=2026-12-25&symbol=SPY&anchor_price=100&anchor_date=2026-01-02&market=0",
        )
        gann = conn.getresponse()
        gann_body = gann.read().decode("utf-8")
        assert gann.status == 200
        assert "square_of_nine" in gann_body
        assert "cycles" in gann_body

        conn.request("GET", "/api/markets")
        markets = conn.getresponse()
        markets_body = markets.read().decode("utf-8")
        assert markets.status == 200
        assert "indices" in markets_body
        assert "crypto" in markets_body

        conn.request("GET", "/../server.py")
        blocked = conn.getresponse()
        assert blocked.status == 404
        blocked.read()
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
