"""calculate(): valuing points, rounding, totals, assumptions and freshness (R5, R12)."""

from datetime import date
from decimal import Decimal

from conftest import BASE_CARD, TODAY, rule, spend

from ccva.calculator import MoneyRange, SpendingProfile, calculate

DATA_MD_SPEND = {"grocery": 600, "dining": 200, "everything_else": 1000}


def money(low, mid, high) -> MoneyRange:
    return MoneyRange(low=Decimal(low), mid=Decimal(mid), high=Decimal(high))


def with_spend(**extra) -> SpendingProfile:
    profile = spend(**DATA_MD_SPEND)
    return profile.model_copy(update=extra)


def test_sample_card_matches_data_md(sample_card):
    result = calculate(sample_card, with_spend(), TODAY)
    assert result.card_id == "example_maple_rewards_visa"
    assert result.year1 == money(220, 560, 900)
    assert result.year2_plus == money(120, 360, 600)


def test_line_order(sample_card):
    result = calculate(sample_card, with_spend(perks_used={"lounge_passes"}), TODAY)
    assert [line.key for line in result.lines] == [
        "grocery",
        "dining",
        "everything_else",
        "bonus:0",
        "perk:lounge_passes",
        "card_fee",
    ]


def test_totals_equal_sum_of_rounded_lines(sample_card):
    result = calculate(sample_card, with_spend(perks_used={"lounge_passes"}), TODAY)
    for year in ("year1", "year2_plus"):
        for level in ("low", "mid", "high"):
            lines = sum(getattr(getattr(line, year), level) for line in result.lines)
            assert getattr(getattr(result, year), level) == lines


def test_cash_back_range_is_flat(make_card):
    card = make_card(earn_rules=[rule("grocery", 2), *BASE_CARD["earn_rules"]])
    result = calculate(card, spend(grocery=500, everything_else=500), TODAY)
    assert result.year2_plus == MoneyRange.flat(Decimal(180))


def test_redemption_style_collapses_range(sample_card):
    result = calculate(sample_card, with_spend(redemption_style="high"), TODAY)
    assert result.year2_plus == MoneyRange.flat(Decimal(600))


def test_round_half_up(make_card):
    fees = {**BASE_CARD["fees"], "purchase_apr": "1.0005"}
    profile = SpendingProfile(carried_balance=Decimal(1000))
    result = calculate(make_card(fees=fees), profile, TODAY)
    interest = next(line for line in result.lines if line.key == "interest")
    assert interest.year1 == MoneyRange.flat(Decimal("-10.01"))
    assert interest.basis == "user_given"


def test_no_negative_zero(make_card):
    result = calculate(make_card(), SpendingProfile(), TODAY)
    fee = next(line for line in result.lines if line.key == "card_fee")
    assert not fee.year2_plus.low.is_signed()
    assert not result.year2_plus.low.is_signed()


def test_large_balance_makes_value_negative(sample_card):
    result = calculate(sample_card, with_spend(carried_balance=Decimal(50000)), TODAY)
    assert result.year2_plus.high < 0


def test_zero_spend(sample_card):
    result = calculate(sample_card, SpendingProfile(), TODAY)
    assert result.year1 == MoneyRange.flat(Decimal(-120))
    assert result.year2_plus == MoneyRange.flat(Decimal(-120))
    bonus = next(line for line in result.lines if line.key == "bonus:0")
    assert bonus.year1 == MoneyRange.flat(Decimal(0))
    assert "not reached" in bonus.note


def test_value_without_perks(sample_card):
    result = calculate(sample_card, with_spend(perks_used={"lounge_passes"}), TODAY)
    assert result.year2_plus == money(120, 400, 680)
    assert result.value_without_perks == money(120, 360, 600)


def test_offers_count_in_year1_only(sample_card):
    result = calculate(sample_card, with_spend(), TODAY)
    bonus = next(line for line in result.lines if line.key == "bonus:0")
    assert bonus.year1 == money(100, 200, 300)
    assert bonus.year2_plus == MoneyRange.flat(Decimal(0))


def test_assumptions_listed(sample_card):
    text = " ".join(calculate(sample_card, with_spend(), TODAY).assumptions)
    for phrase in ("point values", "spending is spread evenly"):
        assert phrase in text
    for phrase in (
        "eligible for the welcome offer",
        "first month",
        "available every year",
        "extra cards",
        "intro rate",
    ):
        assert phrase not in text


def test_conditional_assumptions(make_card):
    card = make_card(
        card_fee={
            "amount": 20,
            "period": "monthly",
            "additional_card": 5,
            "first_year_waived": True,
            "waivers": [],
        },
        earn_rules=[rule("grocery", 2, (500, "monthly"), 1), *BASE_CARD["earn_rules"]],
        intro_rates=[
            {
                "categories": ["grocery"],
                "rate": 5,
                "rate_unit": "percent",
                "stacking": "replaces",
                "duration": {"value": 3, "unit": "months"},
                "spend_cap": None,
                "offer_ends": None,
            }
        ],
        perks=[
            {
                "id": "insurance",
                "name": "Insurance",
                "description": "Travel insurance.",
                "value_if_used": {"low": 0, "high": 0},
                "requires_user_confirmation": False,
            }
        ],
    )
    profile = spend(grocery=400).model_copy(update={"additional_cards": 1})
    text = " ".join(calculate(card, profile, TODAY).assumptions)
    for phrase in (
        "first month",
        "available every year",
        "extra cards",
        "intro rate",
        "spending is spread evenly",
    ):
        assert phrase in text
    assert "eligible for the welcome offer" not in text
    assert "point values" not in text


def test_stale_card_still_calculates(sample_card):
    today = date(2027, 7, 1)
    result = calculate(sample_card, with_spend(), today)
    assert result.freshness == "stale"
    assert result.year2_plus == money(120, 360, 600)


def test_points_assumption_reads_cleanly(sample_card):
    [sentence] = [
        a for a in calculate(sample_card, with_spend(), TODAY).assumptions if "point values" in a
    ]
    assert sentence == (
        "Points are turned into dollars at our point values: 0.5 / 1 / 1.5 cents each "
        "(low / mid / high). How we chose them: low = statement credit; mid = travel booked "
        "through the issuer; high = best partner transfers."
    )


def test_points_assumption_has_one_full_stop(sample_card):
    program = sample_card.points_program.model_copy(update={"valuation_basis": "Our guess."})
    card = sample_card.model_copy(update={"points_program": program})
    [sentence] = [
        a for a in calculate(card, with_spend(), TODAY).assumptions if "point values" in a
    ]
    assert sentence.endswith("How we chose them: Our guess.")


def test_offer_lines_show_cents_in_year2(sample_card):
    result = calculate(sample_card, with_spend(), TODAY)
    bonus = next(line for line in result.lines if line.key == "bonus:0")
    assert str(bonus.year2_plus.mid) == "0.00"
