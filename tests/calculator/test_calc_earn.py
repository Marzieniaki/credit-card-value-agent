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


def shared_cap_card(make_card, amount, period):
    return make_card(
        earn_rules=[rule("grocery", 3), rule("gas", 2), *ONE_PERCENT],
        shared_caps=[
            {
                "categories": ["grocery", "gas"],
                "amount": amount,
                "period": period,
                "rate_after_cap": 1,
            }
        ],
    )


def test_shared_annual_cap_split_by_share(make_card):
    card = shared_cap_card(make_card, 12000, "annual")
    lines = units(annual_earn(card, monthly(grocery=1000, gas=500)))
    assert lines["grocery"] == Decimal("280")
    assert lines["gas"] == Decimal("100")


def test_shared_cap_not_reached(make_card):
    card = shared_cap_card(make_card, 12000, "annual")
    lines = units(annual_earn(card, monthly(grocery=500, gas=250)))
    assert lines["grocery"] == Decimal("180")
    assert lines["gas"] == Decimal("60")


def test_shared_monthly_cap(make_card):
    card = shared_cap_card(make_card, 1000, "monthly")
    lines = units(annual_earn(card, monthly(grocery=600, gas=600)))
    assert lines["grocery"] == Decimal("192")
    assert lines["gas"] == Decimal("132")


def chosen_card(make_card):
    choice = {
        "rate": 3,
        "rate_unit": "percent",
        "cap": None,
        "rate_after_cap": None,
        "choose": 1,
        "options": ["dining", "travel"],
    }
    return make_card(chosen_categories=[choice])


def test_chosen_category_picks_best(make_card):
    card = chosen_card(make_card)
    spend_ = monthly(dining=200, travel=100)
    lines = annual_earn(card, spend_)
    assert units(lines) == {"everything_else": Decimal("12"), "chosen:dining": Decimal("72")}
    assert normal_rate(card, "dining", spend_) == Decimal("0.03")


def test_chosen_category_tie_takes_first_option(make_card):
    lines = annual_earn(chosen_card(make_card), {})
    assert units(lines) == {"everything_else": Decimal("0"), "chosen:dining": Decimal("0")}


def test_cap_bend_points_include_shared_cap(make_card):
    card = shared_cap_card(make_card, 12000, "annual")
    assert Decimal(1000) in cap_bend_points(card, monthly(grocery="0.5", gas="0.5"))


def test_shared_cap_half_cent_rounds_up():
    # Review finding 1. Grocery earns 40,020 5/6 points; × 2.28 cents = $912.475 exactly,
    # which must round half up to 912.48 (not drift to 912.4749… → 912.47).
    from datetime import date
    from pathlib import Path

    from ccva.calculator import calculate
    from ccva.cards import load_card

    path = (
        Path(__file__).parent.parent.parent / "data" / "cards" / "cibc_aventura_visa_infinite.json"
    )
    card = load_card(path, today=date(2026, 12, 11))
    profile = SpendingProfile(monthly_spend={"grocery": Decimal(2250), "gas": Decimal(4662)})
    result = calculate(card, profile, date(2026, 12, 11))
    grocery = next(line for line in result.lines if line.key == "grocery")
    assert grocery.year2_plus.high == Decimal("912.48")


def test_cash_back_shared_cap_half_cent_rounds_up(make_card):
    # 7 % on grocery and gas sharing a $1,000 monthly cap, 0 % after.
    # Grocery: 3.80 × 1000 / 1021.44 × 0.07 × 12 = 3,192 / 1,021.44 = $3.125 exactly → 3.13.
    from conftest import TODAY

    from ccva.calculator import calculate

    card = make_card(
        earn_rules=[rule("grocery", 7), rule("gas", 7), *ONE_PERCENT],
        shared_caps=[
            {
                "categories": ["grocery", "gas"],
                "amount": 1000,
                "period": "monthly",
                "rate_after_cap": 0,
            }
        ],
    )
    profile = SpendingProfile(monthly_spend={"grocery": Decimal("3.80"), "gas": Decimal("1017.64")})
    grocery = next(line for line in calculate(card, profile, TODAY).lines if line.key == "grocery")
    assert grocery.year2_plus.low == Decimal("3.13")
