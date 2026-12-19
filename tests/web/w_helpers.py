"""Helpers for the web tests (named uniquely: other test folders have their own helpers)."""

import json
import sys
import time
from pathlib import Path

import httpx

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
    "GITHUB_TOKEN",
    "FakeClient",
    "FakeGitHub",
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


def make_test_client(
    settings=None, fake=None, today=TODAY, clock=None, visitor=("1.2.3.4", 5000), github=None
):
    """A TestClient over create_app with a fake Claude client and fixed date and clock."""
    from fastapi.testclient import TestClient

    from ccva.web.app import create_app
    from ccva.web.settings import Settings

    fake = fake if fake is not None else FakeClient([])
    extra = {"github_factory": github.factory()} if github is not None else {}
    app = create_app(
        settings or Settings(api_key_present=True),
        lambda: fake,
        today_fn=lambda: today,
        now_fn=clock or Clock(),
        **extra,
    )
    return TestClient(app, client=visitor), app


def start(client, card_id=AVION) -> str:
    r = client.post("/api/sessions", json={"card_id": card_id})
    assert r.status_code == 201, r.text
    return r.json()["session_id"]


GITHUB_TOKEN = "github_pat_TEST_SECRET_123"


class FakeGitHub:
    """Stands in for GitHub's issues API behind httpx.MockTransport: the real client code runs,
    nothing goes over the network. Records every request it receives, in order."""

    def __init__(self, fail_status=None, fail_error=None, bad_json=False, delay=0.0):
        self.issues: list[dict] = []
        self.comments: list[tuple[int, str]] = []
        self.requests: list[httpx.Request] = []
        self.fail_status = fail_status
        self.fail_error = fail_error
        self.bad_json = bad_json
        self.delay = delay  # seconds per call, so parallel requests really overlap

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.delay:
            time.sleep(self.delay)
        if self.fail_error is not None:
            raise self.fail_error
        if self.fail_status is not None:
            return httpx.Response(self.fail_status, text="SECRET BODY")
        if self.bad_json:
            return httpx.Response(200, text="<html>SECRET BODY</html>")
        path = request.url.path
        if request.method == "GET" and path.endswith("/issues"):
            return httpx.Response(200, json=[i for i in self.issues if i.get("state") == "open"])
        if request.method == "POST" and path.endswith("/issues"):
            body = json.loads(request.content)
            number = len(self.issues) + 1
            self.issues.append(
                {"number": number, "state": "open"}
                | {k: body[k] for k in ("title", "body", "labels")}
            )
            return httpx.Response(201, json={"number": number})
        if request.method == "POST" and path.endswith("/comments"):
            number = int(path.split("/")[-2])
            self.comments.append((number, json.loads(request.content)["body"]))
            return httpx.Response(201, json={"id": len(self.comments)})
        return httpx.Response(404, text="SECRET BODY")

    def factory(self):
        from ccva.web.requests import GitHubIssues

        def build(settings):
            return GitHubIssues(
                settings.card_requests_repo,
                GITHUB_TOKEN,
                transport=httpx.MockTransport(self.handle),
            )

        return build
