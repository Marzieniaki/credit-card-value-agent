"""Earning rules R1–R4: which rule applies, caps, shared caps and chosen categories."""

from decimal import Decimal

from conftest import BASE_CARD, rule

from ccva.calculator import MoneyRange, SpendingProfile
from ccva.calculator.earn import annual_earn, cap_bend_points, normal_rate, point_values


def monthly(**amounts) -> dict:
    return {k: Decimal(str(v)) for k, v in amounts.items()}


def units(lines) -> dict:
    return {line.key: line.units for line in lines}


ONE_PERCENT = BASE_CARD["earn_rules"]


def test_everything_else_only(make_card):
    lines = annual_earn(make_card(), monthly(everything_else=1000))
    assert units(lines) == {"everything_else": Decimal("120")}


def test_category_rule_and_fallback(make_card):
    card = make_card(earn_rules=[rule("grocery", 2), *ONE_PERCENT])
    lines = annual_earn(card, monthly(grocery=500, dining=100))
    assert [line.key for line in lines] == ["grocery", "everything_else"]
    assert units(lines) == {"grocery": Decimal("120"), "everything_else": Decimal("12")}


def test_category_without_rule_uses_everything_else(make_card):
    lines = annual_earn(make_card(), monthly(streaming=50))
    assert units(lines) == {"everything_else": Decimal("6")}


def test_foreign_currency_fallback_and_own_rule(make_card):
    assert units(annual_earn(make_card(), monthly(foreign_currency=300))) == {
        "everything_else": Decimal("36")
    }
    card = make_card(earn_rules=[rule("foreign_currency", 0), *ONE_PERCENT])
    assert units(annual_earn(card, monthly(foreign_currency=300))) == {
        "foreign_currency": Decimal("0"),
        "everything_else": Decimal("0"),
    }


def capped_grocery_card(make_card):
    return make_card(earn_rules=[rule("grocery", 4, (1000, "monthly"), 1), *ONE_PERCENT])


def test_monthly_cap_exact_and_one_over(make_card):
    card = capped_grocery_card(make_card)
    assert units(annual_earn(card, monthly(grocery=1000)))["grocery"] == Decimal("480")
    assert units(annual_earn(card, monthly(grocery=1001)))["grocery"] == Decimal("480.12")


def test_annual_cap(make_card):
    card = make_card(earn_rules=[rule("grocery", 5, (6000, "annual"), 1), *ONE_PERCENT])
    assert units(annual_earn(card, monthly(grocery=600)))["grocery"] == Decimal("312")


def test_large_spend_over_monthly_cap_is_exact(make_card):
    card = capped_grocery_card(make_card)
    assert units(annual_earn(card, monthly(grocery=20000)))["grocery"] == Decimal("2760")


def test_points_card_units_are_points(sample_card):
    lines = annual_earn(sample_card, monthly(grocery=600, dining=200, everything_else=1000))
    assert units(lines) == {
        "grocery": Decimal("28800"),
        "dining": Decimal("7200"),
        "everything_else": Decimal("12000"),
    }


def test_point_values(sample_card, make_card):
    assert point_values(sample_card, SpendingProfile()) == MoneyRange(
        low=Decimal("0.005"), mid=Decimal("0.01"), high=Decimal("0.015")
    )
    high = SpendingProfile(redemption_style="high")
    assert point_values(sample_card, high) == MoneyRange.flat(Decimal("0.015"))
    assert point_values(make_card(), SpendingProfile()) == MoneyRange.flat(Decimal(1))


def test_normal_rate(make_card, sample_card):
    card = make_card(earn_rules=[rule("grocery", 2), *ONE_PERCENT])
    assert normal_rate(card, "grocery", {}) == Decimal("0.02")
    assert normal_rate(card, "dining", {}) == Decimal("0.01")
    assert normal_rate(sample_card, "grocery", {}) == Decimal(4)


def test_cap_bend_points_monthly_and_annual(make_card):
    card = capped_grocery_card(make_card)
    mix = monthly(grocery="0.5", everything_else="0.5")
    assert cap_bend_points(card, mix) == [Decimal(2000)]
    annual = make_card(earn_rules=[rule("grocery", 5, (6000, "annual"), 1), *ONE_PERCENT])
    assert cap_bend_points(annual, monthly(grocery=1)) == [Decimal(500)]
