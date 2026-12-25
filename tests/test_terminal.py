"""Terminal chart and timing payloads."""

import threading
from datetime import date
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from gann_astro_engine.terminal.data import equal_house, lahiri_ayanamsa, natal_payload, sky_payload, timing_payload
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


def test_timing_payload_has_session_note():
    payload = timing_payload(date(2026, 12, 14))
    assert "09:30" in payload["session"]
    assert "trade" in payload["note"]


def test_terminal_page_and_static_assets():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "orrery" in html
    assert "/app.css" in html
    assert "/app.js" in html
    assert (STATIC / "app.css").is_file()
    assert (STATIC / "app.js").is_file()

    server = ThreadingHTTPServer(("127.0.0.1", 0), TerminalHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        conn = HTTPConnection(host, port, timeout=5)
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

        conn.request("GET", "/../server.py")
        blocked = conn.getresponse()
        assert blocked.status == 404
        blocked.read()
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
