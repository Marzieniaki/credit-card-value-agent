"""Card requests: the GitHub issues client against a fake GitHub (no network)."""

from datetime import date

import httpx
import pytest
from w_helpers import GITHUB_TOKEN, FakeGitHub

from ccva.web.requests import GITHUB_ERRORS, CleanRequest, GitHubIssues, file_request
from ccva.web.settings import Settings

TODAY = date(2026, 12, 18)
REPO = "owner/requests"


def client(fake):
    return fake.factory()(Settings(card_requests_repo=REPO, card_requests_token_present=True))


def test_new_request_creates_an_issue():
    fake = FakeGitHub()
    assert file_request(client(fake), CleanRequest("TD", "Aeroplan"), TODAY) == "created"
    issue = fake.issues[0]
    assert issue["title"] == "TD: Aeroplan" and issue["labels"] == ["card-request"]
    assert "```text\nBank: TD\nCard: Aeroplan\n```" in issue["body"]


def test_repeat_adds_a_comment():
    fake = FakeGitHub()
    gh = client(fake)
    file_request(gh, CleanRequest("TD", "Aeroplan"), TODAY)
    assert file_request(gh, CleanRequest("TD", "AEROPLAN"), TODAY) == "added"
    assert len(fake.issues) == 1
    assert fake.comments == [(1, "+1: requested again on 2026-12-18.")]


def test_calls_use_the_right_urls_and_headers():
    fake = FakeGitHub()
    file_request(client(fake), CleanRequest("TD", "Aeroplan"), TODAY)
    get, post = fake.requests
    assert str(get.url) == (
        "https://api.github.com/repos/owner/requests/issues"
        "?state=open&labels=card-request&per_page=100"
    )
    assert post.method == "POST" and post.url.path == "/repos/owner/requests/issues"
    assert get.headers["authorization"] == f"Bearer {GITHUB_TOKEN}"
    assert get.headers["accept"] == "application/vnd.github+json"
    assert get.headers["x-github-api-version"] == "2022-11-28"


@pytest.mark.parametrize(
    "setup",
    [
        {"fail_status": 500},
        {"fail_status": 401},
        {"fail_error": httpx.ConnectTimeout("t")},
        {"bad_json": True},
    ],
)
def test_failures_raise_github_errors(setup):
    fake = FakeGitHub(**setup)
    with pytest.raises(GITHUB_ERRORS):
        file_request(client(fake), CleanRequest("TD", "Aeroplan"), TODAY)


def test_repr_hides_the_key():
    gh = client(FakeGitHub())
    assert isinstance(gh, GitHubIssues)
    assert GITHUB_TOKEN not in repr(gh)
