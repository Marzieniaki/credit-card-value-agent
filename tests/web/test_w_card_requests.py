"""Card requests: GET /api/banks and POST /api/card-requests, with a fake GitHub."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from w_helpers import AVION, GITHUB_TOKEN, TODAY, Clock, FakeClient, FakeGitHub, make_test_client

from ccva.web.app import create_app
from ccva.web.requests import BANKS
from ccva.web.settings import Settings

READY = Settings(
    api_key_present=True, card_requests_repo="owner/requests", card_requests_token_present=True
)
UNAVAILABLE = "Card requests aren't available right now."


def post(client, **body):
    return client.post("/api/card-requests", json={"bank": "TD", "card": "Aeroplan"} | body)


@pytest.fixture
def fake():
    return FakeGitHub()


@pytest.fixture
def both(fake):
    return make_test_client(settings=READY, github=fake)


@pytest.fixture
def client(both):
    return both[0]


def test_banks_endpoint(client):
    r = client.get("/api/banks")
    assert r.status_code == 200
    assert r.json() == list(BANKS)


def test_new_request_opens_an_issue(client, fake):
    r = post(client)
    assert r.status_code == 201 and r.json() == {"status": "created"}
    assert fake.issues[0]["title"] == "TD: Aeroplan"
    assert fake.issues[0]["labels"] == ["card-request"]


def test_repeat_adds_a_comment(client, fake):
    post(client)
    r = post(client)
    assert r.status_code == 201 and r.json() == {"status": "added"}
    assert len(fake.issues) == 1 and len(fake.comments) == 1


def test_repeat_ignores_case_and_other(client, fake):  # Review Focus 4
    r = post(client, bank="Other", bank_other="rbc royal bank", card="ION+")
    assert r.json() == {"status": "created"}
    r = post(client, bank="RBC Royal Bank", card="ion+")
    assert r.json() == {"status": "added"}
    assert len(fake.issues) == 1


def test_unknown_bank_is_422(client, fake):
    r = post(client, bank="Bank of Nowhere")
    assert r.status_code == 422
    assert r.json() == {"detail": "Please choose a bank from the list."}
    assert fake.requests == []


def test_other_without_name_is_422(client):
    r = post(client, bank="Other")
    assert r.status_code == 422
    assert r.json() == {"detail": "Please type the bank's name."}


def test_extra_field_is_422(client, fake):
    r = post(client, email="x@example.com")
    assert r.status_code == 422
    assert r.json() == {"detail": "Please check your input and try again."}
    assert fake.requests == []


def test_fourth_from_one_visitor_is_429(client, fake):
    for i in range(3):
        assert post(client, card=f"Card {i}").status_code == 201
    r = post(client, card="Card 3")
    assert r.status_code == 429
    assert r.json() == {"detail": "You've sent 3 card requests today. Please try again tomorrow."}
    assert len(fake.issues) == 3


def test_other_visitor_still_allowed(both, fake):
    client, app = both
    for i in range(4):
        post(client, card=f"Card {i}")
    other = TestClient(app, client=("5.6.7.8", 5000))
    assert post(other, card="Card 9").status_code == 201


def test_fifty_first_of_the_day_is_429(fake):
    settings = Settings(
        api_key_present=True,
        card_requests_repo="owner/requests",
        card_requests_token_present=True,
        card_requests_per_day=2,
        card_requests_per_visitor=10,
    )
    client, _ = make_test_client(settings=settings, github=fake)
    assert post(client, card="A").status_code == 201
    assert post(client, card="B").status_code == 201
    r = post(client, card="C")
    assert r.status_code == 429
    assert r.json() == {
        "detail": "We've had a lot of card requests today. Please try again tomorrow."
    }


def test_new_day_resets_limits(fake):
    day = {"today": TODAY}
    app = create_app(
        READY,
        lambda: FakeClient([]),
        today_fn=lambda: day["today"],
        now_fn=Clock(),
        github_factory=fake.factory(),
    )
    client = TestClient(app, client=("1.2.3.4", 5000))
    for i in range(3):
        post(client, card=f"Card {i}")
    assert post(client, card="Card 3").status_code == 429
    day["today"] = TODAY + timedelta(days=1)
    assert post(client, card="Card 3").status_code == 201


def test_not_configured_is_503_and_uses_nothing(fake):
    client, app = make_test_client(settings=Settings(api_key_present=True), github=fake)
    for i in range(4):
        r = post(client, card=f"Card {i}")
        assert r.status_code == 503
        assert r.json() == {"detail": UNAVAILABLE}
    assert fake.requests == []
    assert app.state.request_daily.has_room(TODAY)
    assert app.state.request_visitors.has_room(TODAY, "1.2.3.4")
    assert app.state.request_visitors._counts == {}


def test_github_failure_is_503_logs_no_secrets(client, fake, caplog):
    fake.fail_status = 500
    with caplog.at_level(logging.INFO, logger="ccva.web"):
        r = post(client)
    assert r.status_code == 503 and r.json() == {"detail": UNAVAILABLE}
    assert "card request failed: HTTPStatusError status=500" in caplog.text
    for secret in ("SECRET BODY", GITHUB_TOKEN, "Aeroplan"):
        assert secret not in caplog.text, secret
    fake.fail_status = None
    for i in range(3):
        assert post(client, card=f"Card {i}").status_code == 201  # the failure used nothing


def test_github_timeout_is_503(client, fake):
    fake.fail_error = httpx.ReadTimeout("t")
    r = post(client)
    assert r.status_code == 503 and r.json() == {"detail": UNAVAILABLE}


def test_github_bad_json_is_unavailable(client, fake):  # Review Focus 3
    fake.bad_json = True
    r = post(client)
    assert r.status_code == 503 and r.json() == {"detail": UNAVAILABLE}


def test_key_never_in_any_response(fake):
    client, _ = make_test_client(settings=READY, github=fake)
    responses = [client.get("/api/banks"), post(client), post(client, bank="Nowhere")]
    responses += [post(client, card=f"Card {i}") for i in range(3)]  # ends in a 429
    fake.fail_status = 401
    other, _ = make_test_client(settings=READY, github=fake)
    responses.append(post(other))
    off, _ = make_test_client(settings=Settings(api_key_present=True), github=fake)
    responses.append(post(off))
    assert {r.status_code for r in responses} >= {200, 201, 422, 429, 503}
    for r in responses:
        assert GITHUB_TOKEN not in r.text
        assert all(GITHUB_TOKEN not in v for v in r.headers.values())


def test_parallel_requests_respect_visitor_limit(client, fake):  # Review Focus 2
    fake.delay = 0.05  # without it the fake answers at once and requests never overlap
    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(lambda i: post(client, card=f"Card {i}").status_code, range(10)))
    assert sorted(codes) == [201] * 3 + [429] * 7
    assert len(fake.issues) == 3


def test_cards_still_work_when_github_is_down(client, fake):
    fake.fail_status = 500
    assert post(client).status_code == 503
    r = client.get("/api/cards")
    assert r.status_code == 200 and len(r.json()) == 5
    assert client.post("/api/sessions", json={"card_id": AVION}).status_code == 201


def test_slow_github_does_not_stall_the_cards():
    # A GitHub outage must not break the card check: slow card requests from many visitors
    # must not take every server worker, so the card list still answers at once.
    fake = FakeGitHub(delay=0.5)
    settings = Settings(
        api_key_present=True,
        card_requests_repo="owner/requests",
        card_requests_token_present=True,
        trusted_proxy_hops=1,
    )
    app = create_app(
        settings,
        lambda: FakeClient([]),
        today_fn=lambda: TODAY,
        now_fn=Clock(),
        github_factory=fake.factory(),
    )
    with TestClient(app) as client:  # one event loop, so one shared pool of workers

        def request(i):
            return client.post(
                "/api/card-requests",
                json={"bank": "TD", "card": f"Card {i}"},
                headers={"X-Forwarded-For": f"10.0.0.{i}"},
            ).status_code

        with ThreadPoolExecutor(max_workers=45) as pool:
            codes = pool.map(request, range(45))
            time.sleep(0.3)  # the card requests are now in flight
            started = time.monotonic()
            cards = client.get("/api/cards")
            took = time.monotonic() - started
            codes = list(codes)
    assert cards.status_code == 200
    assert took < 1.5, f"/api/cards took {took:.1f}s behind slow card requests"
    assert set(codes) <= {201, 503}
    # turned-away requests gave their place back: only the ones GitHub took are counted
    assert codes.count(201) == len(fake.issues) == app.state.request_daily._count
    assert 503 in codes
