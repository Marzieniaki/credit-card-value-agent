"""Shared test helpers for the calculator: small cards, the sample card and the two personas."""

import copy
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ccva.calculator import SpendingProfile
from ccva.cards import load_card
from ccva.cards.schema import CardRecord

TODAY = date(2026, 12, 7)
SAMPLE_PATH = (
    Path(__file__).parent.parent / "fixtures" / "cards" / "example_maple_rewards_visa.json"
)

# A valid cash-back card that earns 1 % on everything, with no fee and no offers.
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


def rule(category: str, rate, cap=None, after=None, unit: str = "percent") -> dict:
    """One earn rule as a dict; `cap` is (amount, period) or None."""
    return {
        "category": category,
        "rate": rate,
        "rate_unit": unit,
        "cap": None if cap is None else {"amount": cap[0], "period": cap[1]},
        "rate_after_cap": after,
    }


@pytest.fixture
def make_card():
    """Build a valid CardRecord from BASE_CARD, replacing top-level keys."""

    def _make(**changes) -> CardRecord:
        card = copy.deepcopy(BASE_CARD)
        card.update(copy.deepcopy(changes))
        return CardRecord.model_validate(card)

    return _make


@pytest.fixture
def sample_card() -> CardRecord:
    return load_card(SAMPLE_PATH, today=TODAY)


def spend(**amounts) -> SpendingProfile:
    """A profile with only monthly spending set."""
    return SpendingProfile(monthly_spend={k: Decimal(str(v)) for k, v in amounts.items()})


LIGHT_SPEND = {
    "grocery": 300,
    "dining": 100,
    "gas": 100,
    "transit": 0,
    "travel": 0,
    "recurring_bills": 100,
    "drugstore": 0,
    "entertainment": 0,
    "streaming": 20,
    "foreign_currency": 0,
    "everything_else": 380,
}
HEAVY_SPEND = {
    "grocery": 1200,
    "dining": 500,
    "gas": 300,
    "transit": 100,
    "travel": 400,
    "recurring_bills": 300,
    "drugstore": 100,
    "entertainment": 100,
    "streaming": 50,
    "foreign_currency": 300,
    "everything_else": 1500,
}


@pytest.fixture
def light_profile() -> SpendingProfile:
    return spend(**LIGHT_SPEND)


@pytest.fixture
def heavy_profile() -> SpendingProfile:
    return spend(**HEAVY_SPEND)
