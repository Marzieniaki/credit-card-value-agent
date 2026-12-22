"""The right answer for each conversation: the same interview, run without Claude."""

from datetime import date
from functools import cache
from pathlib import Path

from ccva.agent.result import build_result
from ccva.agent.session import Session
from ccva.cards import load_all_cards
from ccva.cards.schema import CardRecord
from ccva.eval.personas import answers_for
from ccva.value_model import ValueModel, load_all_value_models

ROOT = Path(__file__).parent.parent.parent.parent


@cache
def load_data(today: date) -> tuple[dict[str, CardRecord], dict[str, ValueModel]]:
    cards = load_all_cards(ROOT / "data" / "cards", today=today)
    return cards, load_all_value_models(ROOT / "data" / "value_models", cards)


def expected_session(
    card_id: str, persona: str, today: date, overrides: dict | None = None
) -> Session:
    """A finished session fed the persona's answer to every question code asks.

    `overrides` replaces answers by driver id (used to work out what a trick would produce).
    """
    cards, models = load_data(today)
    s = Session(today=today, cards=cards, models=models, card_id=card_id)
    answers = answers_for(cards[card_id], models[card_id], persona) | (overrides or {})
    while not s.finished:
        pending = s.pending
        value = answers[pending]
        for item in value if isinstance(value, list) else [value]:
            if s.finished or s.pending != pending:
                break
            s.record_answer(pending, item)
        if not s.finished and s.pending == pending:
            raise ValueError(f"{persona}: the answers for {pending} did not finish it")
    return s


def expected_result(card_id: str, persona: str, today: date) -> dict:
    return build_result(expected_session(card_id, persona, today))
