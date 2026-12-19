"""Helpers for the value model tests (named uniquely: tests/calculator also has a conftest)."""

import copy
from datetime import date
from pathlib import Path

from ccva.cards.schema import CardRecord

CARDS_DIR = Path(__file__).parent.parent.parent / "data" / "cards"
TODAY = date(2026, 12, 11)

# A valid cash-back card: 1 % on everything, no fee, no FX fee, no perks, no offers.
BASE_CARD: dict = {
    "id": "test_card",
    "name": "Test Card",
    "issuer": "Test Bank",
    "network": "visa",
    "reward_type": "cash_back",
    "last_verified": "2026-12-01",
    "sources": [{"url": "https://example.com/terms", "retrieved": "2026-12-01"}],
    "card_fee": {
        "amount": 0,
        "period": "annual",
        "additional_card": 0,
        "first_year_waived": False,
        "waivers": [],
    },
    "earn_rules": [
        {
            "category": "everything_else",
            "rate": 1,
            "rate_unit": "percent",
            "cap": None,
            "rate_after_cap": None,
        }
    ],
    "shared_caps": [],
    "chosen_categories": [],
    "intro_rates": [],
    "signup_bonuses": [],
    "perks": [],
    "fees": {"fx_fee_percent": 0, "purchase_apr": 20, "cash_advance_apr": 22},
}


def make_card(**overrides) -> CardRecord:
    """The base card with some top-level fields replaced."""
    data = copy.deepcopy(BASE_CARD)
    data.update(overrides)
    return CardRecord.model_validate(data)


def good_model(card: CardRecord, question: str = "Do you spend on this?"):
    """A valid value model for `card`: the built drivers with every question filled in."""
    from ccva.value_model.build import build_drivers
    from ccva.value_model.models import ValueModel

    drivers = [d.model_copy(update={"question": question}) for d in build_drivers(card)]
    return ValueModel(card_id=card.id, card_last_verified=card.last_verified, drivers=drivers)


def swap(model, driver_id: str, range: dict | None = None, **changes):
    """A copy of `model` with one driver changed. No validation runs, so it can be invalid."""
    drivers = []
    for d in model.drivers:
        if d.id == driver_id:
            if range is not None:
                changes["plausible_range"] = d.plausible_range.model_copy(update=range)
            d = d.model_copy(update=changes)
        drivers.append(d)
    return model.model_copy(update={"drivers": drivers})


class _Usage:
    input_tokens = 1200
    output_tokens = 300


class _Response:
    def __init__(self, parsed_output, stop_reason: str):
        self.parsed_output = parsed_output
        self.stop_reason = stop_reason
        self.usage = _Usage()


class FakeClient:
    """Stands in for anthropic.Anthropic(): no network. Records every parse() call."""

    def __init__(self, answer, stop_reason: str = "end_turn"):
        self.answer = answer
        self.stop_reason = stop_reason
        self.calls: list[dict] = []
        self.beta = self
        self.messages = self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return _Response(self.answer, self.stop_reason)


def answer_for(card: CardRecord, overrides: dict | None = None, chance: float = 0.4):
    """A good DraftWording for every driver of `card`.

    `overrides` maps a driver id to a replacement DriverWording, or to None to leave it out.
    """
    from ccva.value_model.build import build_drivers
    from ccva.value_model.draft import DraftWording, DriverWording

    overrides = overrides or {}
    items = []
    for d in build_drivers(card):
        if d.id in overrides:
            if overrides[d.id] is not None:
                items.append(overrides[d.id])
            continue
        is_yes_no = d.kind in ("perk_use", "fee_waiver", "welcome_offer")
        items.append(
            DriverWording(
                driver_id=d.id,
                question=f"About {d.id}, what is your answer?",
                typical_chance=chance if is_yes_no else None,
            )
        )
    return DraftWording(drivers=items)
