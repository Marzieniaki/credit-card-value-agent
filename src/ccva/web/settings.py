"""Settings read once from the environment, and today's date in Toronto."""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

TORONTO = ZoneInfo("America/Toronto")
REPO_FORM = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")


def _repo(raw: str) -> str:
    """CARD_REQUESTS_REPO if it is in owner/name form, else "" (card requests stay off)."""
    raw = raw.strip()
    if not raw:
        return ""
    if REPO_FORM.fullmatch(raw) and raw.split("/")[1] not in (".", ".."):
        return raw
    logging.getLogger("ccva.web").warning(
        "CARD_REQUESTS_REPO is not in owner/name form; card requests are off."
    )
    return ""


@dataclass(frozen=True)
class Settings:
    daily_conversation_limit: int = 100
    daily_spend_limit_usd: Decimal = Decimal(10)
    conversations_per_visitor: int = 5
    messages_per_conversation: int = 20
    message_max_chars: int = 500
    min_seconds_between_messages: float = 2
    conversation_idle_minutes: float = 30
    trusted_proxy_hops: int = 0  # proxies in front whose X-Forwarded-For entry is trusted
    api_key_present: bool = False  # the key itself is never stored here
    card_requests_repo: str = ""  # the private requests repository, owner/name
    card_requests_token_present: bool = False  # its key is never stored here either
    card_requests_per_visitor: int = 3
    card_requests_per_day: int = 50

    @property
    def card_requests_ready(self) -> bool:
        return bool(self.card_requests_repo) and self.card_requests_token_present

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "Settings":
        def get(name: str, convert, default):
            raw = environ.get(name, "").strip()
            return convert(raw) if raw else default

        d = cls()
        return cls(
            daily_conversation_limit=get(
                "DAILY_CONVERSATION_LIMIT", int, d.daily_conversation_limit
            ),
            daily_spend_limit_usd=get("DAILY_SPEND_LIMIT_USD", Decimal, d.daily_spend_limit_usd),
            conversations_per_visitor=get(
                "CONVERSATIONS_PER_VISITOR", int, d.conversations_per_visitor
            ),
            messages_per_conversation=get(
                "MESSAGES_PER_CONVERSATION", int, d.messages_per_conversation
            ),
            message_max_chars=get("MESSAGE_MAX_CHARS", int, d.message_max_chars),
            min_seconds_between_messages=get(
                "MIN_SECONDS_BETWEEN_MESSAGES", float, d.min_seconds_between_messages
            ),
            conversation_idle_minutes=get(
                "CONVERSATION_IDLE_MINUTES", float, d.conversation_idle_minutes
            ),
            trusted_proxy_hops=get("TRUSTED_PROXY_HOPS", int, d.trusted_proxy_hops),
            api_key_present=bool(environ.get("ANTHROPIC_API_KEY", "").strip()),
            card_requests_repo=_repo(environ.get("CARD_REQUESTS_REPO", "")),
            card_requests_token_present=bool(environ.get("CARD_REQUESTS_TOKEN", "").strip()),
            card_requests_per_visitor=get(
                "CARD_REQUESTS_PER_VISITOR", int, d.card_requests_per_visitor
            ),
            card_requests_per_day=get("CARD_REQUESTS_PER_DAY", int, d.card_requests_per_day),
        )


def toronto_today(now: datetime | None = None) -> date:
    """Today's date in Toronto (counters reset at Toronto midnight)."""
    return (now or datetime.now(TORONTO)).astimezone(TORONTO).date()
