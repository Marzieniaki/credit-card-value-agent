"""welcome_offer_eligible: a person who can't get the new-cardholder offer gets no bonus,
no intro rate and no first-year fee waiver."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from ccva.calculator import SpendingProfile, calculate
from ccva.cards import load_card

TODAY = date(2026, 12, 11)
CARDS = Path(__file__).parent.parent.parent / "data" / "cards"


def card(card_id):
    return load_card(CARDS / f"{card_id}.json", today=TODAY)


def profile(eligible, **update):
    base = SpendingProfile(monthly_spend={"everything_else": Decimal(3000)}, **update)
    return base.model_copy(update={"welcome_offer_eligible": eligible})


def line(result, key):
    return next(item for item in result.lines if item.key == key)


def test_not_eligible_drops_signup_bonus():
    avion = card("rbc_avion_visa_infinite")
    eligible = calculate(avion, profile(True), TODAY)
    assert any(item.key.startswith("bonus:") and item.year1.mid > 0 for item in eligible.lines)

    result = calculate(avion, profile(False), TODAY)
    assert not any(item.key.startswith("bonus:") for item in result.lines)
    assert result.year1.mid == result.year2_plus.mid


def test_not_eligible_drops_intro_rate():
    cash_back = card("rbc_cash_back_mastercard")
    assert any(i.key.startswith("intro:") for i in calculate(cash_back, profile(True), TODAY).lines)

    result = calculate(cash_back, profile(False), TODAY)
    assert not any(item.key.startswith("intro:") for item in result.lines)


def test_not_eligible_pays_first_year_fee():
    aventura = card("cibc_aventura_visa_infinite")
    result = calculate(aventura, profile(False, additional_cards=1), TODAY)

    assert line(result, "card_fee").year1.mid == Decimal("-139.00")
    extra = line(result, "additional_cards")
    assert extra.year1 == extra.year2_plus
    assert "extra cards" not in " ".join(result.assumptions)


def test_eligible_is_the_default(heavy_profile):
    assert SpendingProfile().welcome_offer_eligible is True
    aventura = card("cibc_aventura_visa_infinite")
    explicit = heavy_profile.model_copy(update={"welcome_offer_eligible": True})
    assert calculate(aventura, heavy_profile, TODAY) == calculate(aventura, explicit, TODAY)
    assert line(calculate(aventura, heavy_profile, TODAY), "card_fee").year1.mid == 0


def test_no_eligibility_assumption_line(heavy_profile):
    for path in CARDS.glob("*.json"):
        record = load_card(path, today=TODAY)
        for eligible in (True, False):
            update = {"welcome_offer_eligible": eligible}
            result = calculate(record, heavy_profile.model_copy(update=update), TODAY)
            assert not any("eligible for the welcome offer" in a for a in result.assumptions)
