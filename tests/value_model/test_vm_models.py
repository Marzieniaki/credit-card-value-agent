"""Task 1: data shapes and the shared range table."""

from decimal import Decimal

import pytest
from pydantic import ValidationError
from vm_helpers import make_card

from ccva.value_model.models import Driver, Range
from ccva.value_model.ranges import (
    BALANCE_RANGE,
    everything_else_range,
    folded_categories,
    spend_range,
)

CHANCE = Range(low=Decimal(0), typical=Decimal("0.5"), high=Decimal(1), unit="chance")
CHOSEN = {
    "choose": 1,
    "options": ["dining", "gas"],
    "rate": 3,
    "rate_unit": "percent",
    "cap": None,
    "rate_after_cap": None,
}


def test_range_rejects_out_of_order():
    with pytest.raises(ValidationError):
        Range(low=Decimal(5), typical=Decimal(1), high=Decimal(9), unit="dollars")


def test_driver_forbids_unknown_fields():
    with pytest.raises(ValidationError):
        Driver(id="x", kind="perk_use", ref="p", question="", plausible_range=CHANCE, extra=1)


def test_driver_is_frozen():
    driver = Driver(id="x", kind="perk_use", ref="p", question="", plausible_range=CHANCE)
    with pytest.raises(ValidationError):
        driver.question = "Changed?"


def test_spend_range_grocery():
    assert spend_range("grocery") == Range(
        low=Decimal(200), typical=Decimal(600), high=Decimal(1500), unit="dollars_per_month"
    )


def test_spend_range_foreign_currency():
    assert spend_range("foreign_currency") == Range(
        low=Decimal(0), typical=Decimal(100), high=Decimal(1000), unit="dollars_per_month"
    )


def test_balance_range():
    assert BALANCE_RANGE == Range(
        low=Decimal(0), typical=Decimal(0), high=Decimal(5000), unit="dollars"
    )


def test_everything_else_range_per_card(real_cards):
    expected = {
        "cibc_aventura_visa_infinite": (200, 1580, 6400),
        "rbc_avion_visa_infinite": (400, 2280, 7800),
        "rbc_cash_back_mastercard": (200, 1530, 6400),
        "rbc_cash_back_preferred_world_elite_mastercard": (200, 1300, 5500),
        "wealthsimple_visa_infinite_plus": (400, 2430, 8800),
    }
    assert set(expected) == set(real_cards)
    for card_id, (low, typical, high) in expected.items():
        r = everything_else_range(real_cards[card_id])
        assert (r.low, r.typical, r.high, r.unit) == (low, typical, high, "dollars_per_month")


def test_everything_else_on_a_card_listing_nothing_is_the_full_sum():
    r = everything_else_range(make_card())
    assert (r.low, r.typical, r.high) == (400, 2430, 8800)


def test_folded_categories_avion(real_cards):
    assert folded_categories(real_cards["rbc_avion_visa_infinite"]) == [
        "grocery",
        "dining",
        "gas",
        "transit",
        "recurring_bills",
        "drugstore",
        "entertainment",
        "streaming",
    ]


def test_foreign_currency_is_never_folded():
    assert "foreign_currency" not in folded_categories(make_card())


def test_chosen_options_are_not_folded():
    card = make_card(chosen_categories=[CHOSEN])
    folded = folded_categories(card)
    assert "dining" not in folded and "gas" not in folded
    r = everything_else_range(card)
    assert (r.low, r.typical, r.high) == (400, 2430 - 200 - 200, 8800 - 800 - 600)
