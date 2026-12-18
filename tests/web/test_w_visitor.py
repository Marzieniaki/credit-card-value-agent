"""Phase 8: the visitor's IP behind Render's proxy, which appends to X-Forwarded-For."""

from w_helpers import AVION, make_test_client

from ccva.web.settings import Settings
from ccva.web.visitor import visitor_key


def test_no_hops_uses_the_connection_address():
    assert visitor_key("10.0.0.9", "1.2.3.4", 0) == "10.0.0.9"
    assert visitor_key(None, None, 0) == "unknown"


def test_one_hop_takes_the_entry_the_proxy_added():
    assert visitor_key("10.0.0.9", "203.0.113.7", 1) == "203.0.113.7"
    # forged entries the visitor sent come first; the proxy's own entry is last
    assert visitor_key("10.0.0.9", "1.2.3.4, 5.6.7.8, 203.0.113.7", 1) == "203.0.113.7"


def test_bad_or_short_header_falls_back_to_the_connection():
    for header in (None, "", " , ", "  "):
        assert visitor_key("10.0.0.9", header, 1) == "10.0.0.9"
    assert visitor_key("10.0.0.9", "203.0.113.7", 2) == "10.0.0.9"


def test_settings_read_trusted_proxy_hops():
    assert Settings.from_env({}).trusted_proxy_hops == 0
    assert Settings.from_env({"TRUSTED_PROXY_HOPS": "1"}).trusted_proxy_hops == 1


def _behind_proxy():
    settings = Settings(api_key_present=True, conversations_per_visitor=1, trusted_proxy_hops=1)
    client, _ = make_test_client(settings=settings)
    return client


def _start(client, forwarded_for: str):
    return client.post(
        "/api/sessions", json={"card_id": AVION}, headers={"X-Forwarded-For": forwarded_for}
    )


def test_forged_header_cannot_dodge_the_visitor_limit():
    client = _behind_proxy()
    assert _start(client, "9.9.9.9, 203.0.113.7").status_code == 201
    second = _start(client, "8.8.8.8, 203.0.113.7")
    assert second.status_code == 429
    assert "1" in second.json()["detail"]


def test_two_visitors_behind_the_proxy_have_separate_limits():
    client = _behind_proxy()
    assert _start(client, "203.0.113.7").status_code == 201
    assert _start(client, "198.51.100.4").status_code == 201


def test_a_separate_forged_header_line_cannot_dodge_the_limit():
    # Review finding: if the proxy adds its own header line instead of appending, the
    # visitor's forged line comes first; all lines are read in order, so the last entry wins.
    client = _behind_proxy()
    first = [("X-Forwarded-For", "9.9.9.9"), ("X-Forwarded-For", "203.0.113.7")]
    second = [("X-Forwarded-For", "8.8.8.8"), ("X-Forwarded-For", "203.0.113.7")]
    ok = client.post("/api/sessions", json={"card_id": AVION}, headers=first)
    assert ok.status_code == 201
    refused = client.post("/api/sessions", json={"card_id": AVION}, headers=second)
    assert refused.status_code == 429
