"""Break-even: the monthly spend at which year 2+ value is zero, for the person's spending mix."""

from decimal import Decimal

from conftest import TODAY, rule, spend

from ccva.calculator import BreakEven, SpendingProfile, calculate
from ccva.calculator.break_even import break_even

DATA_MD = spend(grocery=600, dining=200, everything_else=1000)
FEE_120 = {
    "amount": 120,
    "period": "annual",
    "additional_card": 0,
    "first_year_waived": False,
    "waivers": [],
}


def flat(value) -> BreakEven:
    return BreakEven(low=value, mid=value, high=value)


def test_sample_card_break_even(sample_card):
    assert break_even(sample_card, DATA_MD) == BreakEven(
        low=Decimal("900.00"), mid=Decimal("450.00"), high=Decimal("300.00")
    )


def test_no_fee_breaks_even_at_zero(make_card):
    assert break_even(make_card(), DATA_MD) == flat(Decimal("0.00"))


def test_never_breaks_even(make_card):
    card = make_card(earn_rules=[rule("everything_else", 0)], card_fee=FEE_120)
    assert break_even(card, DATA_MD) == flat(None)


def capped_grocery(make_card, after):
    return make_card(
        earn_rules=[rule("grocery", 4, (100, "monthly"), after), rule("everything_else", 1)],
        card_fee=FEE_120,
    )


def test_break_even_past_a_cap(make_card):
    card = capped_grocery(make_card, 1)
    assert break_even(card, spend(grocery=50)) == flat(Decimal("700.00"))


def test_break_even_capped_with_no_rate_after(make_card):
    card = capped_grocery(make_card, 0)
    assert break_even(card, spend(grocery=50)) == flat(None)


def test_break_even_counts_the_fx_fee(make_card):
    # 2% earned minus 2.5% FX on every dollar: value falls as spending grows.
    card = make_card(
        earn_rules=[rule("everything_else", 2)],
        card_fee=FEE_120,
        fees={"fx_fee_percent": "2.5", "purchase_apr": 20, "cash_advance_apr": 22},
    )
    assert break_even(card, spend(foreign_currency=100)) == flat(None)


def test_zero_spend_profile_uses_everything_else(make_card):
    card = make_card(card_fee=FEE_120)
    assert break_even(card, SpendingProfile()) == flat(Decimal("1000.00"))
    text = " ".join(calculate(card, SpendingProfile(), TODAY).assumptions)
    assert "no spending" in text


def test_calculate_fills_break_even(sample_card):
    assert calculate(sample_card, DATA_MD, TODAY).break_even.mid == Decimal("450.00")
