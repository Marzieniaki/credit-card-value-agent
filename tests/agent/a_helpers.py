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
    """A session whose interview has ended with these answers (state set directly)."""
    s = session_for(card_id, today)
    s.answers = Answers(
        known={k: Decimal(v) for k, v in known.items()}, dont_know=frozenset(dont_know)
    )
    s.decision = decide(s.cards[card_id], s.models[card_id], s.answers, 1, today)
    s.pending = None
    s.finished = True
    return s
