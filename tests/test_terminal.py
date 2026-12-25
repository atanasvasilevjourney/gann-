"""Terminal chart and timing payloads."""

from datetime import date

from gann_astro_engine.terminal.data import equal_house, lahiri_ayanamsa, natal_payload, sky_payload, timing_payload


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
