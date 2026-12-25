"""Automated research briefs for each change in the imaged sky cycle."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from gann_astro_engine.astro.cycles import (
    SIGNS,
    detect_eclipses,
    detect_ingresses,
    detect_lunations,
    detect_stations,
)
from gann_astro_engine.astro.ephemeris import longitude_table
from gann_astro_engine.astro.timing import moon_conjunctions, moon_mars_oppositions
from gann_astro_engine.core.types import CycleEvent
from gann_astro_engine.terminal.data import PLANET_MEANINGS, sky_payload

PHASE_NAMES = (
    "New moon",
    "Waxing crescent",
    "First quarter",
    "Waxing gibbous",
    "Full moon",
    "Waning gibbous",
    "Last quarter",
    "Waning crescent",
)

WATCH = "Watch point only. Confirm with price. This is not a trade call."

KIND_LABELS = {
    "ingress": "Sign ingress",
    "station_retrograde": "Retrograde station",
    "station_direct": "Direct station",
    "new_moon": "New moon",
    "full_moon": "Full moon",
    "solar_eclipse": "Solar eclipse",
    "solar_eclipse_partial": "Partial solar eclipse",
    "lunar_eclipse": "Lunar eclipse",
    "lunar_eclipse_partial": "Partial lunar eclipse",
    "moon_phase": "Moon phase",
    "moon_conjunction": "Moon contact",
    "moon_mars_opposition": "Moon-Mars opposition",
}


def moon_phase_name(angle: float) -> str:
    return PHASE_NAMES[round(((angle % 360.0) / 360.0) * 8) % 8]


def _sign(longitude: float) -> str:
    return SIGNS[int(longitude % 360.0 // 30)]


def _phase_events(table) -> list[CycleEvent]:
    events: list[CycleEvent] = []
    previous = None
    for stamp, row in table.iterrows():
        angle = (float(row["geo_Moon_lon"]) - float(row["geo_Sun_lon"])) % 360.0
        name = moon_phase_name(angle)
        if previous and name != previous and name not in {"New moon", "Full moon"}:
            events.append(
                CycleEvent(
                    timestamp=datetime(stamp.year, stamp.month, stamp.day, tzinfo=timezone.utc),
                    kind="moon_phase",
                    body="Moon",
                    detail=name,
                )
            )
        previous = name
    return events


def _collect_changes(start: date, end: date) -> list[CycleEvent]:
    table = longitude_table(start - timedelta(days=1), end)
    lunations = detect_lunations(table)
    events: list[CycleEvent] = []
    events.extend(event for event in detect_stations(table, "geocentric") if event.body not in {"TrueNode", "MeanNode"})
    events.extend(event for event in detect_ingresses(table, "geocentric") if event.body not in {"TrueNode", "MeanNode"})
    events.extend(lunations)
    events.extend(detect_eclipses(table, lunations))
    events.extend(_phase_events(table))
    for hit in moon_conjunctions(start, end, orb=1.0):
        events.append(
            CycleEvent(
                timestamp=datetime(hit.date.year, hit.date.month, hit.date.day, tzinfo=timezone.utc),
                kind="moon_conjunction",
                body="Moon",
                detail=hit.detail,
            )
        )
    for hit in moon_mars_oppositions(start, end, orb=2.0):
        events.append(
            CycleEvent(
                timestamp=datetime(hit.date.year, hit.date.month, hit.date.day, tzinfo=timezone.utc),
                kind="moon_mars_opposition",
                body="Moon",
                detail=hit.detail,
            )
        )
    return sorted(
        [event for event in events if start <= event.timestamp.date() <= end],
        key=lambda event: (event.timestamp, event.kind, event.body),
    )


def _ingress_sign(detail: str) -> str:
    return detail.split(" ", 1)[0] if detail else ""


def _change_brief(event: CycleEvent, today: date) -> dict:
    day = event.timestamp.date()
    body = event.body
    meaning = PLANET_MEANINGS.get(body, "a cycle marker")
    label = KIND_LABELS.get(event.kind, event.kind.replace("_", " "))
    if event.kind == "ingress":
        sign = _ingress_sign(event.detail)
        title = f"{body} enters {sign}"
        text = (
            f"The sky image changes as {body} crosses into {sign}. "
            f"{body} is read here as {meaning.lower()}. "
            f"A sign change is a new backdrop for that theme, not a price direction."
        )
    elif event.kind == "station_retrograde":
        title = f"{body} stations retrograde"
        text = (
            f"{body} turns from direct to retrograde in the geocentric sky. "
            f"The usual reading is a review of {meaning.lower()}. "
            f"Station days can coincide with slower or choppier tape. Price still has to confirm."
        )
    elif event.kind == "station_direct":
        title = f"{body} stations direct"
        text = (
            f"{body} turns from retrograde to direct. "
            f"Themes tied to {meaning.lower()} may start to move forward again. "
            f"The station is a clock mark. It does not say whether price rises or falls."
        )
    elif event.kind == "new_moon":
        title = "New moon"
        text = (
            "The Moon meets the Sun and the imaged cycle starts a new lunation. "
            "A new moon can mark the open of a swing. It can also pass with no turn."
        )
    elif event.kind == "full_moon":
        title = "Full moon"
        text = (
            "The Moon stands opposite the Sun. A full moon is a cycle marker. "
            "It can coincide with a climax, a high, or a low. Price still has to confirm."
        )
    elif "eclipse" in event.kind:
        title = label
        text = (
            f"An eclipse falls near the lunar nodes ({event.detail or 'node contact'}). "
            "Eclipses are stronger cycle markers than an ordinary lunation. "
            "They flag a window to watch, not a required high or low."
        )
    elif event.kind == "moon_phase":
        title = f"Moon enters {event.detail}"
        text = (
            f"The Moon-Sun angle moves the imaged phase to {event.detail}. "
            "Phase changes describe the lunar cycle. They do not forecast the next candle."
        )
    elif event.kind == "moon_conjunction":
        other = event.detail.split("-")[-1] if event.detail else "another body"
        title = f"Moon meets {other}"
        text = (
            f"The Moon comes within 1° of {other}. "
            f"{other} is read as {PLANET_MEANINGS.get(other, 'a market theme').lower()}. "
            "A lunar contact is a same-day watch point."
        )
    elif event.kind == "moon_mars_opposition":
        title = "Moon opposite Mars"
        text = (
            f"The Moon stands near opposition to Mars ({event.detail}). "
            "Mars is read as drive and conflict. The opposition is a timing window only."
        )
    else:
        title = f"{body} {label.lower()}"
        text = f"{label} for {body}. {event.detail}".strip()

    if day < today:
        status = "passed"
    elif day == today:
        status = "today"
    else:
        status = "ahead"

    return {
        "date": day.isoformat(),
        "kind": event.kind,
        "label": label,
        "body": body,
        "title": title,
        "text": text,
        "watch": WATCH,
        "status": status,
        "detail": event.detail,
    }


def _current_brief(when: date, changes: list[dict]) -> dict:
    sky = sky_payload(when)
    phase = moon_phase_name(sky["moon_phase_angle"])
    moon = next(planet for planet in sky["planets"] if planet["name"] == "Moon")
    retrogrades = [planet["name"] for planet in sky["planets"] if planet["retrograde"] and planet["name"] not in {"MeanNode", "TrueNode"}]
    today_changes = [item for item in changes if item["date"] == when.isoformat()]
    nearby_lunation = next(
        (
            item for item in changes
            if item["kind"] in {"new_moon", "full_moon"} and abs((date.fromisoformat(item["date"]) - when).days) <= 1
        ),
        None,
    )
    aspects = [
        item for item in sky["aspects"]
        if {item["body_a"], item["body_b"]} != {"MeanNode", "TrueNode"}
    ][:3]
    aspect_text = (
        "; ".join(
            f"{item['body_a']} {item['aspect']} {item['body_b']} (orb {item['orb']:.2f}°)"
            for item in aspects
        )
        if aspects
        else "no major aspect inside the current orb"
    )
    retro_text = ", ".join(retrogrades) if retrogrades else "none of the listed bodies"
    if today_changes:
        change_text = "; ".join(item["title"] for item in today_changes)
    elif nearby_lunation and phase in {"New moon", "Full moon"}:
        change_text = f"{nearby_lunation['title']} is the nearby lunation, dated {nearby_lunation['date']}"
    else:
        change_text = "no ingress, station, lunation, or lunar contact on this date"
    return {
        "date": when.isoformat(),
        "title": f"Sky image for {when.isoformat()}: {phase}",
        "phase": phase,
        "moon_sign": moon["sign"],
        "body": (
            f"The Moon is in {moon['sign']} at {moon['degree_in_sign']}°, in a {phase.lower()} phase. "
            f"Retrograde bodies: {retro_text}. "
            f"Closest major aspects: {aspect_text}. "
            f"Cycle changes on this date: {change_text}."
        ),
        "watch": WATCH,
        "retrogrades": retrogrades,
        "aspects": aspects,
    }


@lru_cache(maxsize=32)
def _brief_payload(when: date, span: int) -> dict:
    start = when - timedelta(days=3)
    end = when + timedelta(days=span)
    changes = [_change_brief(event, when) for event in _collect_changes(start, end)]
    return {
        "date": when.isoformat(),
        "span_days": span,
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "current": _current_brief(when, changes),
        "changes": changes,
        "note": "Each brief describes a change in the imaged astro cycle. These are research notes and watch points, not trade calls.",
    }


def brief_payload(when: date | None = None, span: int = 21) -> dict:
    """Write a current sky brief and one note for each cycle change in the window."""
    when = when or date.today()
    span = max(7, min(int(span), 45))
    payload = dict(_brief_payload(when, span))
    payload["generated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return payload
