"""Task 2: the app: cards, starting and ending conversations, the result, limits, headers."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from w_helpers import AVION, TODAY, Clock, finished_session, make_test_client, start

from ccva.web.app import BASELINE, TABLE_NOTE, create_app
from ccva.web.settings import Settings
from ccva.web.store import Conversation

LIMIT = "The demo has reached today's limit. Please try again tomorrow."
EXPIRED = "This conversation has expired. Choose Start over to begin again."


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def both(clock):
    return make_test_client(clock=clock)


@pytest.fixture
def client(both):
    return both[0]


@pytest.fixture
def app(both):
    return both[1]


def test_cards_lists_five_with_fields(client):
    r = client.get("/api/cards")
    assert r.status_code == 200
    cards = r.json()
    assert len(cards) == 5
    assert set(cards[0]) >= {"id", "name", "issuer", "fee", "last_verified", "freshness", "sources"}


def test_start_returns_session_and_opening(client):
    r = client.post("/api/sessions", json={"card_id": AVION})
    assert r.status_code == 201
    body = r.json()
    assert len(body["session_id"]) >= 40
    assert body["card"]["id"] == AVION
    assert body["opening"] == (
        "I'd like to check whether the RBC Avion Visa Infinite is worth it for me."
    )
    from ccva.agent import INTRO

    assert body["intro"] == INTRO


def test_start_errors(client):
    assert client.post("/api/sessions", json={"card_id": "nope"}).status_code == 404
    late, _ = make_test_client(today=TODAY + timedelta(days=400))  # every card stale
    assert late.post("/api/sessions", json={"card_id": AVION}).status_code == 409
    nokey, _ = make_test_client(settings=Settings(api_key_present=False))
    r = nokey.post("/api/sessions", json={"card_id": AVION})
    assert (r.status_code, r.json()) == (503, {"detail": "The demo is not available right now."})
    assert client.post("/api/sessions", json={"card_id": AVION, "x": 1}).status_code == 422


def test_daily_cap():
    s = Settings(api_key_present=True, daily_conversation_limit=2, conversations_per_visitor=10)
    c, _ = make_test_client(settings=s)
    codes = [c.post("/api/sessions", json={"card_id": AVION}).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    assert c.post("/api/sessions", json={"card_id": AVION}).json() == {"detail": LIMIT}


def test_visitor_cap():
    c, app = make_test_client(visitor=("1.2.3.4", 5000))
    assert [start(c) for _ in range(5)]
    r = c.post("/api/sessions", json={"card_id": AVION})
    assert r.status_code == 429
    assert r.json() == {
        "detail": "You've reached today's limit of 5 checks. Please try again tomorrow."
    }
    other = TestClient(app, client=("5.6.7.8", 5000))
    assert other.post("/api/sessions", json={"card_id": AVION}).status_code == 201


def test_refused_start_is_not_counted():
    s = Settings(api_key_present=True, daily_conversation_limit=1)
    c, _ = make_test_client(settings=s)
    assert c.post("/api/sessions", json={"card_id": "nope"}).status_code == 404
    assert c.post("/api/sessions", json={"card_id": AVION}).status_code == 201


def test_spend_limit_blocks_new_conversations(client, app):
    app.state.spend.add(TODAY, app.state.settings.daily_spend_limit_usd)
    r = client.post("/api/sessions", json={"card_id": AVION})
    assert (r.status_code, r.json()) == (429, {"detail": LIMIT})


def test_delete_ends_conversation(client):
    sid = start(client)
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    r = client.get(f"/api/sessions/{sid}/result")
    assert (r.status_code, r.json()) == (404, {"detail": EXPIRED})
    assert client.delete(f"/api/sessions/{sid}").status_code == 404


def test_result_before_end_is_409(client):
    sid = start(client)
    assert client.get(f"/api/sessions/{sid}/result").status_code == 409


LIVE_CHECK = {
    "carried_balance": 0,
    "spend:everything_else": 2000,
    "spend:foreign_currency": 100,
    "redemption_style": "2.33",
}


def test_result_after_end_has_everything(client, app, clock):
    sid = app.state.store.add(
        Conversation(session=finished_session(AVION, LIVE_CHECK), last_used_at=clock())
    )
    body = client.get(f"/api/sessions/{sid}/result").json()
    assert body["verdict"] == "worth_it"
    assert body["ranges"]["year2_plus"] == {"low": "287.16", "mid": "489.59", "high": "951.66"}
    assert body["breakdown"]["year2_plus"]["mid"] == "489.59"
    assert body["baseline"] == BASELINE and body["table_note"] == TABLE_NOTE
    assert body["disclaimer"].startswith("This tool gives an estimate for education only.")
    assert "**" not in body["disclaimer"] and ">" not in body["disclaimer"]


def test_idle_conversation_expires(client, clock):
    sid = start(client)
    clock.advance(31 * 60)
    assert client.get(f"/api/sessions/{sid}/result").status_code == 404


def test_security_headers(client):
    for path in ("/", "/api/cards"):
        h = client.get(path).headers
        assert "default-src 'self'" in h["content-security-policy"]
        assert "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff"
        assert h["referrer-policy"] == "no-referrer"


def test_body_over_4kb_rejected(client):
    r = client.post(
        "/api/sessions",
        content=b'{"card_id":"' + b"a" * 5000 + b'"}',
        headers={"content-type": "application/json"},
    )
    # FastAPI's limiter answers before the app's handlers, in plain text; the page never sends
    # this much (500 characters is at most about 3,000 bytes of JSON).
    assert r.status_code == 413


def test_api_key_never_returned(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-SECRET123")
    import os

    from w_helpers import FakeClient

    app = create_app(Settings.from_env(os.environ), lambda: FakeClient([]), today_fn=lambda: TODAY)
    c = TestClient(app)
    responses = [
        c.get("/"),
        c.get("/api/cards"),
        c.post("/api/sessions", json={"card_id": AVION}),
        c.post("/api/sessions", json={}),
    ]
    for r in responses:
        assert "SECRET123" not in r.text
        assert all("SECRET123" not in v for v in r.headers.values())


def test_validation_errors_are_plain(client):
    r = client.post("/api/sessions", json={})
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)


def test_page_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "<!DOCTYPE html>" in r.text


@pytest.mark.parametrize(
    ("daily", "per_visitor", "allowed"),
    [(100, 5, 5), (3, 10, 3)],
)
def test_parallel_starts_never_pass_the_caps(monkeypatch, daily, per_visitor, allowed):
    """Ten starts at once: the caps hold, because checking and counting happen together."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    import ccva.web.app as web_app

    real_session = web_app.Session

    def slow_session(**kwargs):
        time.sleep(0.05)  # widen the gap between "is there room?" and "count it"
        return real_session(**kwargs)

    monkeypatch.setattr(web_app, "Session", slow_session)
    s = Settings(
        api_key_present=True,
        daily_conversation_limit=daily,
        conversations_per_visitor=per_visitor,
    )
    c, app = make_test_client(settings=s)
    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(
            pool.map(
                lambda _: c.post("/api/sessions", json={"card_id": AVION}).status_code, range(10)
            )
        )
    assert codes.count(201) == allowed
    assert codes.count(429) == 10 - allowed
    assert len(app.state.store._convs) == allowed


def test_conversation_log_lines_reach_the_server_output():
    """The real server (fastapi run) prints the one-line conversation log, without pytest's help."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    code = "import logging, ccva.web.app; logging.getLogger('ccva.web').info('probe line')"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert "probe line" in r.stderr


def test_table_note_says_not_sure_not_unasked():
    # Every question is asked now: only perks the person wasn't sure about count as not used.
    assert "weren't asked" not in TABLE_NOTE
    assert "perks you weren't sure about count as not used" in TABLE_NOTE
