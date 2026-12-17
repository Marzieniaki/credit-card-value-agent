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
