"""Conversations in memory, the daily counters and the spending estimate.

Everything here lives in this process's memory, so the app must run as one process.
"""

import logging
import secrets
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ccva.agent import Session

log = logging.getLogger("ccva.web")

# US dollars per million tokens for claude-opus-5-5 (cache write = 1.25 x input).
PRICES = {
    "input_tokens": Decimal(4),
    "output_tokens": Decimal(20),
    "cache_read_input_tokens": Decimal("0.20"),
    "cache_creation_input_tokens": Decimal(5),
}


def cost_usd(tokens: Mapping[str, int]) -> Decimal:
    """Estimated price of these tokens (not rounded)."""
    return sum(
        (Decimal(tokens.get(k, 0)) * price / 1_000_000 for k, price in PRICES.items()),
        Decimal(0),
    )


@dataclass
class Conversation:
    session: Session
    last_used_at: float
    messages_sent: int = 0
    last_message_at: float | None = None
    busy: bool = False


class DailyCounter:
    """At most `limit` starts per Toronto day."""

    def __init__(self, limit: int):
        self.limit = limit
        self._day: date | None = None
        self._count = 0
        self._lock = threading.Lock()

    def has_room(self, today: date) -> bool:
        with self._lock:
            return today != self._day or self._count < self.limit

    def try_start(self, today: date) -> bool:
        with self._lock:
            if today != self._day:
                self._day, self._count = today, 0
            if self._count >= self.limit:
                return False
            self._count += 1
            return True

    def release(self, today: date) -> None:
        """Give back a start counted today (one that didn't go through)."""
        with self._lock:
            if today == self._day and self._count > 0:
                self._count -= 1


class VisitorCounter:
    """At most `limit` starts per visitor (IP address) per Toronto day; kept only in memory."""

    def __init__(self, limit: int):
        self.limit = limit
        self._day: date | None = None
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def has_room(self, today: date, visitor: str) -> bool:
        with self._lock:
            return today != self._day or self._counts.get(visitor, 0) < self.limit

    def try_start(self, today: date, visitor: str) -> bool:
        with self._lock:
            if today != self._day:
                self._day, self._counts = today, {}
            if self._counts.get(visitor, 0) >= self.limit:
                return False
            self._counts[visitor] = self._counts.get(visitor, 0) + 1
            return True

    def release(self, today: date, visitor: str) -> None:
        """Give back a start this visitor counted today (one that didn't go through)."""
        with self._lock:
            if today == self._day and self._counts.get(visitor, 0) > 0:
                self._counts[visitor] -= 1
                if not self._counts[visitor]:
                    del self._counts[visitor]


class DailySpend:
    """Estimated API spending per Toronto day."""

    def __init__(self, limit_usd: Decimal):
        self.limit_usd = limit_usd
        self._day: date | None = None
        self._total = Decimal(0)
        self._lock = threading.Lock()

    def _roll(self, today: date) -> None:
        if today != self._day:
            self._day, self._total = today, Decimal(0)

    def add(self, today: date, dollars: Decimal) -> None:
        with self._lock:
            self._roll(today)
            self._total += dollars

    def total(self, today: date) -> Decimal:
        with self._lock:
            self._roll(today)
            return self._total

    def over(self, today: date) -> bool:
        return self.total(today) >= self.limit_usd


class Store:
    """Conversations by unguessable id; idle ones are swept away."""

    def __init__(self, idle_minutes: float):
        self.idle_seconds = idle_minutes * 60
        self._convs: dict[str, Conversation] = {}
        self.lock = threading.Lock()

    def add(self, conv: Conversation) -> str:
        cid = secrets.token_urlsafe(32)
        with self.lock:
            self._convs[cid] = conv
        return cid

    def get(self, cid: str, now: float) -> Conversation | None:
        with self.lock:
            conv = self._convs.get(cid)
            if conv is not None:
                conv.last_used_at = now
            return conv

    def remove(self, cid: str) -> Conversation | None:
        with self.lock:
            return self._convs.pop(cid, None)

    def sweep(self, now: float) -> list[Conversation]:
        with self.lock:
            old = [
                cid
                for cid, c in self._convs.items()
                if not c.busy and now - c.last_used_at > self.idle_seconds
            ]
            return [self._convs.pop(cid) for cid in old]


def log_end(conv: Conversation, reason: str) -> None:
    """One line per finished conversation: counts only, never message text."""
    s = conv.session
    log.info(
        "conversation %s: card=%s messages=%d result=%s tokens in=%d out=%d "
        "cache_read=%d cache_write=%d",
        reason,
        s.card_id,
        conv.messages_sent,
        s.finished,
        s.tokens["input_tokens"],
        s.tokens["output_tokens"],
        s.tokens["cache_read_input_tokens"],
        s.tokens["cache_creation_input_tokens"],
    )
