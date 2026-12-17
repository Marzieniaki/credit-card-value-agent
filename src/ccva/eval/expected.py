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
        s.record_answer(s.pending, answers[s.pending])
    return s


def expected_result(card_id: str, persona: str, today: date) -> dict:
    return build_result(expected_session(card_id, persona, today))


def line_drivers(card: CardRecord, model: ValueModel, line_key: str) -> set[str] | None:
    """The drivers a breakdown line depends on; None if the line cannot be compared."""
    ids = {d.id for d in model.drivers}
    spend = {d.id for d in model.drivers if d.kind in ("spend_category", "foreign_spend")}
    points = {"redemption_style"} if card.points_program is not None else set()
    if line_key == "fx_fee":
        return {d.id for d in model.drivers if d.kind == "foreign_spend"}
    if line_key.startswith("bonus:"):
        return spend | points
    if line_key == "card_fee":
        return {i for i in ids if i.startswith("waiver:")}
    if line_key == "interest":
        return {"carried_balance"}
    if line_key.startswith("perk:"):
        return {line_key} if line_key in ids else None
    needs = None
    if f"spend:{line_key}" in ids:
        needs = {f"spend:{line_key}"} | points
    elif "spend:everything_else" in ids and ":" not in line_key:
        needs = {"spend:everything_else"} | points  # a category folded into everything_else
    if needs is not None and line_key == "everything_else":
        if not any(rule.category == "foreign_currency" for rule in card.earn_rules):
            # Foreign spending earns at the base rate in this line on such cards.
            needs |= {d.id for d in model.drivers if d.kind == "foreign_spend"}
    return needs
