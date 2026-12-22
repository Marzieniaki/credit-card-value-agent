"""Helpers for the agent tests (named uniquely: other test folders have their own helpers)."""

from datetime import date
from decimal import Decimal
from functools import cache
from pathlib import Path

from ccva.agent.session import Session
from ccva.cards import load_all_cards
from ccva.questions import Answers, decide
from ccva.value_model import load_all_value_models

ROOT = Path(__file__).parent.parent.parent
TODAY = date(2026, 12, 16)
AVION = "rbc_avion_visa_infinite"
WS = "wealthsimple_visa_infinite_plus"
PREFERRED = "rbc_cash_back_preferred_world_elite_mastercard"


@cache
def data():
    cards = load_all_cards(ROOT / "data" / "cards", today=TODAY)
    return cards, load_all_value_models(ROOT / "data" / "value_models", cards)


def session_for(card_id: str | None = None, today: date = TODAY) -> Session:
    cards, models = data()
    return Session(today=today, cards=cards, models=models, card_id=card_id)


def finished_session(card_id: str, known: dict, dont_know=(), today: date = TODAY) -> Session:
    """A session whose interview has ended with these answers (state set directly).

    Every driver is asked, so a driver not in `known` is recorded as "not sure"."""
    s = session_for(card_id, today)
    unsure = {d.id for d in s.models[card_id].drivers} - set(known)
    s.answers = Answers(
        known={k: Decimal(v) for k, v in known.items()},
        dont_know=frozenset(dont_know) | unsure,
    )
    s.asked = len(s.models[card_id].drivers)
    s.decision = decide(s.cards[card_id], s.models[card_id], s.answers, s.asked, today)
    s.pending = None
    s.finished = True
    return s


def plain_answer(d):
    """A plain answer a person might give: typical amounts, no to perks, yes to the offer."""
    unit = d.plausible_range.unit
    if d.kind == "welcome_offer":
        return True
    if unit == "chance":
        return False
    if unit == "cents_per_point":
        return "mid"
    if unit == "cards":
        return int(d.plausible_range.typical)
    return float(d.plausible_range.typical)


def answered_session(card_id: str, overrides: dict | None = None) -> Session:
    """A session run through the real interview. `overrides` maps a driver id to the value,
    or list of values sent one message at a time, the person gives for it."""
    s = session_for(card_id)
    left = {k: list(v) if isinstance(v, list) else [v] for k, v in (overrides or {}).items()}
    while not s.finished:
        d = s.driver(s.pending)
        values = left.get(d.id)
        s.record_answer(d.id, values.pop(0) if values else plain_answer(d))
    return s


# --- a fake Claude client: replays scripted turns, records every request -----------------

import copy  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from types import SimpleNamespace  # noqa: E402


def text(s: str):
    return SimpleNamespace(type="text", text=s)


def tool(id: str, name: str, input):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def thinking():
    return SimpleNamespace(type="thinking", thinking="", signature="sig")


@dataclass
class Turn:
    blocks: list
    stop_reason: str = "end_turn"
    usage: dict = field(default_factory=lambda: {"input_tokens": 100, "output_tokens": 20})


class _Stream:
    def __init__(self, turn: Turn):
        self._turn = turn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        for b in self._turn.blocks:
            if b.type == "text":
                yield b.text

    def get_final_message(self):
        return SimpleNamespace(
            content=list(self._turn.blocks),
            stop_reason=self._turn.stop_reason,
            usage=SimpleNamespace(**self._turn.usage),
        )


class FakeClient:
    def __init__(self, turns: list[Turn]):
        self.turns = list(turns)
        self.requests: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        if not self.turns:
            raise AssertionError("the fake client ran out of scripted turns")
        return _Stream(self.turns.pop(0))
