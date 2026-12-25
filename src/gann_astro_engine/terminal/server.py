"""Local HTTP server for the astro trading terminal."""

from __future__ import annotations

import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from gann_astro_engine.terminal.brief import brief_payload
from gann_astro_engine.terminal.data import manual_payload, natal_payload, sky_payload, timing_payload

STATIC = Path(__file__).parent / "static"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}


class TerminalHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send(self, payload: dict | bytes, content_type: str = "application/json") -> None:
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _static(self, path: str) -> Path | None:
        name = "index.html" if path in {"/", "/index.html"} else path.lstrip("/")
        if not name or ".." in name or name.startswith("/"):
            return None
        candidate = (STATIC / name).resolve()
        try:
            candidate.relative_to(STATIC.resolve())
        except ValueError:
            return None
        if candidate.is_file() and candidate.suffix in CONTENT_TYPES:
            return candidate
        return None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        static = self._static(parsed.path)
        if static is not None:
            self._send(static.read_bytes(), CONTENT_TYPES[static.suffix])
            return
        day = date.fromisoformat(query.get("date", [date.today().isoformat()])[0])
        if parsed.path == "/api/sky":
            self._send(sky_payload(day))
            return
        if parsed.path == "/api/natal":
            zodiac = query.get("zodiac", ["western"])[0]
            self._send(natal_payload(zodiac=zodiac))
            return
        if parsed.path == "/api/timing":
            self._send(timing_payload(day))
            return
        if parsed.path == "/api/manual":
            self._send(manual_payload())
            return
        if parsed.path == "/api/brief":
            try:
                span = int(query.get("span", ["21"])[0])
            except ValueError:
                self.send_error(400, "span must be an integer")
                return
            self._send(brief_payload(day, span))
            return
        self.send_error(404)


def serve(host: str = "127.0.0.1", port: int = 8766) -> None:
    server = ThreadingHTTPServer((host, port), TerminalHandler)
    print(f"Astro terminal: http://{host}:{port}")
    server.serve_forever()
