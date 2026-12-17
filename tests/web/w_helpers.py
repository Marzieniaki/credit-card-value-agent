"""Helpers for the web tests (named uniquely: other test folders have their own helpers)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "agent"))

from a_helpers import (  # noqa: E402
    AVION,
    TODAY,
    FakeClient,
    Turn,
    data,
    finished_session,
    session_for,
    text,
    tool,
)

__all__ = [
    "AVION",
    "TODAY",
    "FakeClient",
    "Turn",
    "data",
    "finished_session",
    "read_sse",
    "session_for",
    "text",
    "tool",
]


def read_sse(body: str) -> list[tuple[str, dict]]:
    """Parse a Server-Sent Events body into (event, data) pairs."""
    events = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        event, data_lines = "message", []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].lstrip())
        if data_lines:
            events.append((event, json.loads("\n".join(data_lines))))
    return events


class Clock:
    """A fake monotonic clock for the app's now_fn."""

    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def make_test_client(settings=None, fake=None, today=TODAY, clock=None, visitor=("1.2.3.4", 5000)):
    """A TestClient over create_app with a fake Claude client and fixed date and clock."""
    from fastapi.testclient import TestClient

    from ccva.web.app import create_app
    from ccva.web.settings import Settings

    fake = fake if fake is not None else FakeClient([])
    app = create_app(
        settings or Settings(api_key_present=True),
        lambda: fake,
        today_fn=lambda: today,
        now_fn=clock or Clock(),
    )
    return TestClient(app, client=visitor), app


def start(client, card_id=AVION) -> str:
    r = client.post("/api/sessions", json={"card_id": card_id})
    assert r.status_code == 201, r.text
    return r.json()["session_id"]
