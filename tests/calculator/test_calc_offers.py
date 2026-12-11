"""Welcome offers, rules R6–R7: sign-up bonus parts and intro rates (year 1 only)."""

from decimal import Decimal

from conftest import BASE_CARD, TODAY, rule, spend

from ccva.calculator.offers import bonus_lines, intro_lines

POINTS_RULES = [rule("everything_else", 1, unit="points_per_dollar")]
POINTS_PROGRAM = {
    "name": "Test Points",
    "cents_per_point": {"low": 0.5, "mid": 1, "high": 1.5},
    "valuation_basis": "test",
}


def bonus(amount, min_spend, window, unit="points", frequency="once", ends=None):
    return {
        "amount": amount,
        "unit": unit,
        "min_spend": min_spend,
        "window_months": window,
        "frequency": frequency,
        "offer_ends": ends,
    }


def points_card(make_card, *bonuses):
    return make_card(
        reward_type="points",
        earn_rules=POINTS_RULES,
        points_program=POINTS_PROGRAM,
        signup_bonuses=list(bonuses),
    )


def only(lines):
    [line] = lines
    return line


def test_bonus_reached_exactly(make_card):
    card = points_card(make_card, bonus(20000, 3000, 3))
    line = only(bonus_lines(card, spend(everything_else=1000), TODAY))
    assert (line.key, line.kind, line.is_points) == ("bonus:0", "bonus", True)
    assert line.units == Decimal(20000)
    assert "reached" in line.note
    assert "not reached" not in line.note


def test_bonus_not_reached(make_card):
    card = points_card(make_card, bonus(20000, 3000, 3))
    line = only(bonus_lines(card, spend(everything_else=999), TODAY))
    assert line.units == 0
    assert "not reached" in line.note


def test_bonus_counts_foreign_spend(make_card):
    card = points_card(make_card, bonus(20000, 3000, 3))
    profile = spend(everything_else=900, foreign_currency=100)
    assert only(bonus_lines(card, profile, TODAY)).units == Decimal(20000)


def test_bonus_min_zero_needs_a_purchase(make_card):
    card = points_card(make_card, bonus(15000, 0, 12))
    assert only(bonus_lines(card, spend(), TODAY)).units == 0
    assert only(bonus_lines(card, spend(everything_else=1), TODAY)).units == Decimal(15000)


def test_bonus_each_month(make_card):
    card = make_card(signup_bonuses=[bonus(500, 1000, 12, "dollars", "each_month")])
    line = only(bonus_lines(card, spend(everything_else=1000), TODAY))
    assert (line.units, line.is_points) == (Decimal(6000), False)
    assert only(bonus_lines(card, spend(everything_else=999), TODAY)).units == 0


def test_expired_bonus_left_out(make_card):
    card = points_card(make_card, bonus(20000, 0, 3, ends="2026-12-01"))
    line = only(bonus_lines(card, spend(everything_else=5000), TODAY))
    assert line.units == 0
    assert "ended" in line.note


def intro(rate, stacking, duration, cap=None, categories="all", ends=None):
    return {
        "categories": categories,
        "rate": rate,
        "rate_unit": "percent",
        "stacking": stacking,
        "duration": {"value": duration[0], "unit": duration[1]},
        "spend_cap": cap,
        "offer_ends": ends,
    }


def test_intro_adds_with_spend_cap(make_card):
    card = make_card(intro_rates=[intro(5, "adds", (6, "months"), cap=2000)])
    line = only(intro_lines(card, spend(grocery=600, everything_else=400), TODAY))
    assert (line.key, line.kind, line.is_points) == ("intro:0", "intro", False)
    assert line.units == Decimal("100")


def test_intro_replaces_weeks(make_card):
    card = make_card(
        earn_rules=[rule("everything_else", 2)],
        intro_rates=[intro(5, "replaces", (5, "weeks"), cap=10000)],
    )
    line = only(intro_lines(card, spend(everything_else=5200), TODAY))
    assert line.units == Decimal("180")


def test_intro_listed_categories(make_card):
    card = make_card(
        earn_rules=[rule("grocery", 1), *BASE_CARD["earn_rules"]],
        intro_rates=[intro(10, "replaces", (3, "months"), categories=["grocery"])],
    )
    line = only(intro_lines(card, spend(grocery=400, everything_else=600), TODAY))
    assert line.units == Decimal("108")


def test_intro_spend_cap_split_by_share(make_card):
    card = make_card(
        earn_rules=[rule("grocery", 2), *BASE_CARD["earn_rules"]],
        intro_rates=[intro(5, "replaces", (6, "months"), cap=3000)],
    )
    # Intro spend 6000 (grocery 3000, rest 3000) capped at 3000: 1500 each.
    # Extra = 1500 × (5% − 2%) + 1500 × (5% − 1%) = 45 + 60 = 105.
    line = only(intro_lines(card, spend(grocery=500, everything_else=500), TODAY))
    assert line.units == Decimal("105")


def test_expired_intro_left_out(make_card):
    card = make_card(intro_rates=[intro(5, "adds", (6, "months"), ends="2026-12-01")])
    line = only(intro_lines(card, spend(everything_else=1000), TODAY))
    assert line.units == 0
    assert "ended" in line.note


def test_intro_longer_than_a_year_counts_one_year(make_card):
    # Review finding 3: only year 1 is counted, so 24 months of 2 % extra on $1,000 → $240.
    card = make_card(intro_rates=[intro(2, "adds", (24, "months"))])
    line = only(intro_lines(card, spend(everything_else=1000), TODAY))
    assert line.units == Decimal("240")
    assert "year 1" in line.note


def test_each_month_bonus_longer_than_a_year_counts_twelve_months(make_card):
    card = make_card(signup_bonuses=[bonus(10, 0, 24, "dollars", "each_month")])
    line = only(bonus_lines(card, spend(everything_else=100), TODAY))
    assert line.units == Decimal("120")
    assert "year 1" in line.note
