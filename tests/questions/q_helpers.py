"""Helpers for the question selection tests (named uniquely: other test folders have conftests)."""

import copy
from datetime import date
from decimal import Decimal
from pathlib import Path

from ccva.cards.schema import CardRecord
from ccva.value_model import ValueModel, build_drivers

ROOT = Path(__file__).parent.parent.parent
CARDS_DIR = ROOT / "data" / "cards"
MODELS_DIR = ROOT / "data" / "value_models"
TODAY = date(2026, 12, 16)

# A valid cash-back card: 1 % on everything, no fee, no FX fee, APR 20, no perks, no offers.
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
    data = copy.deepcopy(BASE_CARD)
    data.update(overrides)
    return CardRecord.model_validate(data)


def model_for(card: CardRecord, chance: str = "0.5") -> ValueModel:
    """A value model for any card: built drivers, question "Q?", yes/no typical = chance."""
    drivers = []
    for d in build_drivers(card):
        update: dict = {"question": "Q?"}
        if d.plausible_range.unit == "chance":
            update["plausible_range"] = d.plausible_range.model_copy(
                update={"typical": Decimal(chance)}
            )
        drivers.append(d.model_copy(update=update))
    return ValueModel(card_id=card.id, card_last_verified=card.last_verified, drivers=drivers)


def brute_force_range(
    card, model, answers, today, year="year2_plus", low_level="low", high_level="high"
):
    """Referee: over every combination of low/high ends of the unknowns, the minimum value at
    `low_level` and the maximum value at `high_level`, for the given year."""
    from itertools import product

    from ccva.questions.evaluate import typical_values, value_at

    base = typical_values(model) | dict(answers.known)
    unknown = [d for d in model.drivers if d.id not in answers.known]
    lows, highs = [], []
    for ends in product(("low", "high"), repeat=len(unknown)):
        values = dict(base)
        for d, end in zip(unknown, ends, strict=True):
            values[d.id] = getattr(d.plausible_range, end)
        lows.append(value_at(card, model, values, today, year, low_level))
        highs.append(value_at(card, model, values, today, year, high_level))
    return min(lows), max(highs)
