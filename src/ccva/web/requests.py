"""Card requests: a visitor asks for a card that isn't listed yet.

Each request becomes an issue in a private GitHub repository (or a "+1" comment on an open
one). The visitor's text is cleaned so it can't mention anyone or carry Markdown or HTML, and
it only ever appears inside a code block in the issue body, where GitHub makes no links.
"""

import os
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from ccva.web.settings import Settings

OTHER = "Other"
BANKS: tuple[str, ...] = (
    "American Express Canada",
    "BMO",
    "Brim Financial",
    "Canadian Tire Bank",
    "Capital One Canada",
    "CIBC",
    "Desjardins",
    "MBNA",
    "National Bank",
    "Neo Financial",
    "PC Financial",
    "RBC Royal Bank",
    "Rogers Bank",
    "Scotiabank",
    "Simplii Financial",
    "Tangerine",
    "TD",
    "Wealthsimple",
    OTHER,
)
BANK_NAME_MAX = 60
CARD_NAME_MAX = 80
LABEL = "card-request"

REQUEST_MESSAGES = {
    "unknown_bank": "Please choose a bank from the list.",
    "no_bank_name": "Please type the bank's name.",
    "no_card": "Please type the card's name.",
    "bank_too_long": f"Please keep the bank name to {BANK_NAME_MAX} characters or fewer.",
    "card_too_long": f"Please keep the card name to {CARD_NAME_MAX} characters or fewer.",
    "visitor_limit": "You've sent {n} card requests today. Please try again tomorrow.",
    "daily_limit": "We've had a lot of card requests today. Please try again tomorrow.",
    "unavailable": "Card requests aren't available right now.",
}

# Markdown and HTML characters, removed (not escaped) so nothing in them can format or link.
REMOVE = set("<>[]()`*_#|~\\")


def clean_text(text: str) -> str:
    """The text with risky characters removed, "@" spelled out and whitespace collapsed."""
    out = []
    for ch in text:
        if ch.isspace():
            out.append(" ")
        elif unicodedata.category(ch).startswith("C") or ch in REMOVE:
            continue  # control, invisible and direction characters, and Markdown/HTML ones
        elif ch == "@":
            out.append(" at ")  # so nothing mentions anyone
        else:
            out.append(ch)
    return " ".join("".join(out).split())


class CardRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bank: str = Field(max_length=200)
    bank_other: str = Field(default="", max_length=200)
    card: str = Field(max_length=200)


@dataclass(frozen=True)
class CleanRequest:
    bank: str
    card: str

    @property
    def title(self) -> str:
        return f"{self.bank}: {self.card}"


class CardRequestError(Exception):
    """A request the visitor must fix; `key` names its message in REQUEST_MESSAGES."""

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def _field(raw: str, limit: int, too_long: str, empty: str) -> str:
    raw = raw.strip()
    if len(raw) > limit:
        raise CardRequestError(too_long)
    cleaned = clean_text(raw)
    if not cleaned:
        raise CardRequestError(empty)
    return cleaned


def parse_card_request(body: CardRequestBody) -> CleanRequest:
    """The checked and cleaned request, or CardRequestError."""
    if body.bank not in BANKS:
        raise CardRequestError("unknown_bank")
    bank = body.bank
    if bank == OTHER:
        bank = _field(body.bank_other, BANK_NAME_MAX, "bank_too_long", "no_bank_name")
    card = _field(body.card, CARD_NAME_MAX, "card_too_long", "no_card")
    return CleanRequest(bank=bank, card=card)


def issue_body(req: CleanRequest, today: date) -> str:
    return (
        f"Requested from the Piggy Bank site on {today.isoformat()} (Toronto).\n\n"
        f"```text\nBank: {req.bank}\nCard: {req.card}\n```\n"
    )


def comment_body(today: date) -> str:
    return f"+1: requested again on {today.isoformat()}."


# --- GitHub ---------------------------------------------------------------------------------

GITHUB_API = "https://api.github.com"
# What callers treat as "GitHub failed": network errors and timeouts, non-2xx answers
# (HTTPStatusError), and an answer that isn't the JSON we expect.
GITHUB_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError)


class GitHubIssues:
    """The three GitHub issue calls card requests need. Holds the key only inside its client."""

    def __init__(self, repo: str, token: str, transport: httpx.BaseTransport | None = None):
        self.repo = repo
        self._http = httpx.Client(
            base_url=GITHUB_API,
            timeout=10,
            transport=transport,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )

    def __repr__(self) -> str:
        return f"GitHubIssues(repo={self.repo!r})"

    def find_open(self, title: str) -> int | None:
        """The number of the open card request with this title (case ignored), if any."""
        response = self._http.get(
            f"/repos/{self.repo}/issues",
            params={"state": "open", "labels": LABEL, "per_page": 100},
        )
        response.raise_for_status()
        items = response.json()
        if not isinstance(items, list):
            raise TypeError("issues list expected")
        wanted = title.casefold()
        for item in items:
            if item["title"].casefold() == wanted:
                return int(item["number"])
        return None

    def create(self, title: str, body: str) -> None:
        response = self._http.post(
            f"/repos/{self.repo}/issues", json={"title": title, "body": body, "labels": [LABEL]}
        )
        response.raise_for_status()

    def comment(self, number: int, body: str) -> None:
        response = self._http.post(
            f"/repos/{self.repo}/issues/{number}/comments", json={"body": body}
        )
        response.raise_for_status()


def file_request(
    github: GitHubIssues, req: CleanRequest, today: date
) -> Literal["created", "added"]:
    """A "+1" comment on the open issue for this card, or a new issue."""
    number = github.find_open(req.title)
    if number is not None:
        github.comment(number, comment_body(today))
        return "added"
    github.create(req.title, issue_body(req, today))
    return "created"


def default_github_factory(settings: Settings) -> GitHubIssues:
    """The real client; reads the key from the environment only when it is built."""
    return GitHubIssues(settings.card_requests_repo, os.environ["CARD_REQUESTS_TOKEN"].strip())
