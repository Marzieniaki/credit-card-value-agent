"""The working shown under each table row: how its figure was worked out."""

from datetime import date
from decimal import Decimal

from conftest import BASE_CARD, rule, spend

from ccva.calculator import SpendingProfile, calculate
from ccva.calculator.money_text import money_text
from ccva.cards import load_all_cards

TODAY = date(2026, 12, 18)


def real(card_id: str):
    from pathlib import Path

    cards = load_all_cards(Path(__file__).parent.parent.parent / "data" / "cards", today=TODAY)
    return cards[card_id]


def line_for(card, key: str, profile: SpendingProfile):
    return next(line for line in calculate(card, profile, TODAY).lines if line.key == key)


def test_cash_back_working():
    # RBC Cash Back Mastercard: grocery 2 %, no cap
    line = line_for(real("rbc_cash_back_mastercard"), "grocery", spend(grocery=500))
    assert line.working == "$500 a month × 12 × 2% = $120"


def test_cash_back_working_with_cents():
    line = line_for(real("rbc_cash_back_mastercard"), "everything_else", spend(everything_else=333))
    assert line.working == "$333 a month × 12 × 0.5% = $19.98"
    assert line.year2_plus.mid == Decimal("19.98")


def test_points_working():
    # RBC Avion: everything else 1 point per $1, travel 1.25 points per $1
    avion = real("rbc_avion_visa_infinite")
    line = line_for(avion, "everything_else", spend(everything_else=1000))
    assert line.working == "$1,000 a month × 12 × 1 point per $1 = 12,000 points × 1¢ = $120"
    line = line_for(avion, "travel", spend(travel=150))
    assert line.working == "$150 a month × 12 × 1.25 points per $1 = 2,250 points × 1¢ = $22.50"


def test_points_working_at_the_chosen_point_value():
    avion = real("rbc_avion_visa_infinite")
    profile = SpendingProfile(
        monthly_spend={"everything_else": Decimal(1000)}, redemption_style="high"
    )
    line = line_for(avion, "everything_else", profile)
    assert line.working == "$1,000 a month × 12 × 1 point per $1 = 12,000 points × 2.33¢ = $279.60"


def test_no_spending_has_no_working():
    line = line_for(real("rbc_cash_back_mastercard"), "gas", spend(grocery=500))
    assert line.working == ""


def test_monthly_cap_working_names_the_cap(make_card):
    card = make_card(earn_rules=[rule("grocery", 5, (500, "monthly"), 1), *BASE_CARD["earn_rules"]])
    line = line_for(card, "grocery", spend(grocery=800))
    # 500 x 5 % + 300 x 1 % = 28 a month, x 12 = 336
    assert line.working == "$800 a month: 5% on the first $500 a month, then 1%, × 12 = $336"
    assert line.year2_plus.mid == Decimal("336.00")


def test_annual_cap_working_names_the_cap(make_card):
    card = make_card(earn_rules=[rule("grocery", 5, (3000, "annual"), 1), *BASE_CARD["earn_rules"]])
    line = line_for(card, "grocery", spend(grocery=500))
    # 6,000 a year: 3,000 x 5 % + 3,000 x 1 % = 180
    assert (
        line.working == "$500 a month × 12 = $6,000 a year: 5% on the first $3,000, then 1% = $180"
    )


def test_cap_not_reached_is_the_plain_sum(make_card):
    card = make_card(earn_rules=[rule("grocery", 5, (500, "monthly"), 1), *BASE_CARD["earn_rules"]])
    line = line_for(card, "grocery", spend(grocery=400))
    assert line.working == "$400 a month × 12 × 5% = $240"


def test_shared_cap_working():
    # CIBC Aventura: grocery, gas and drugstore share an $80,000 a year cap, then 1 point
    line = line_for(real("cibc_aventura_visa_infinite"), "grocery", spend(grocery=500))
    assert line.working == (
        "$500 a month × 12 × 1.5 points per $1 (up to $80,000 a year, a cap shared with "
        "gas and drugstore; then 1 point per $1) = 9,000 points × 1¢ = $90"
    )


def test_fee_working():
    line = line_for(real("rbc_avion_visa_infinite"), "card_fee", spend())
    assert line.working == "$120 a year"


def test_monthly_fee_working(make_card):
    fee = dict(BASE_CARD["card_fee"], amount=10, period="monthly")
    line = line_for(make_card(card_fee=fee), "card_fee", spend())
    assert line.working == "$10 a month × 12 = $120"


def test_extra_cards_working(make_card):
    fee = dict(BASE_CARD["card_fee"], amount=120, additional_card=50)
    profile = SpendingProfile(additional_cards=2)
    line = line_for(make_card(card_fee=fee), "additional_cards", profile)
    assert line.working == "$50 a year × 2 cards = $100"


def test_foreign_fee_working():
    # RBC Cash Back Mastercard charges 2.5 % on foreign currency purchases
    line = line_for(real("rbc_cash_back_mastercard"), "fx_fee", spend(foreign_currency=100))
    assert line.working == "2.5% × $1,200 of foreign spending a year = $30"


def test_interest_working():
    card = real("rbc_cash_back_mastercard")
    line = line_for(card, "interest", SpendingProfile(carried_balance=Decimal(1000)))
    apr = card.fees.purchase_apr
    assert line.working.startswith(f"$1,000 carried all year × {apr.normalize():f}% = $")


def test_perk_worth_nothing_has_no_working():
    line = line_for(real("rbc_avion_visa_infinite"), "perk:insurance", spend())
    assert line.year2_plus.mid == 0 and line.working == ""


def test_perk_working(sample_card):
    profile = SpendingProfile(perks_used=frozenset({"lounge_passes"}))
    line = line_for(sample_card, "perk:lounge_passes", profile)
    assert line.working == "worth $0 to $80 a year to you; we count the middle, $40"


def test_every_earn_line_on_real_cards_states_its_figure():
    # the figure at the end of each working is the one in the table (cash back),
    # or the points the table note gives (points cards)
    from pathlib import Path

    cards = load_all_cards(Path(__file__).parent.parent.parent / "data" / "cards", today=TODAY)
    profile = spend(grocery=650, gas=120, travel=200, transit=80, everything_else=1100)
    for card in cards.values():
        for line in calculate(card, profile, TODAY).lines:
            if line.kind != "earn" or line.year2_plus.mid == 0:
                continue
            assert line.working, (card.id, line.key)
            assert line.working.endswith(f"= {money_text(line.year2_plus.mid)}"), line
            if card.reward_type == "points":
                assert line.note.replace(" a year.", "") in line.working, line
