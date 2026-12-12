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
