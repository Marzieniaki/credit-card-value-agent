"""Costs and perks, rules R8–R11: card fee, waivers, extra cards, FX fee, interest, perks."""

from decimal import Decimal

from conftest import BASE_CARD, spend

from ccva.calculator import MoneyRange, SpendingProfile
from ccva.calculator.costs import cost_lines, perk_lines


def fee(amount, period="annual", additional=0, first_year_waived=False, waivers=()):
    return {
        "amount": amount,
        "period": period,
        "additional_card": additional,
        "first_year_waived": first_year_waived,
        "waivers": [
            {"id": wid, "condition": f"condition {wid}", "waived_amount": waived}
            for wid, waived in waivers
        ],
    }


def by_key(lines) -> dict:
    return {line.key: line for line in lines}


def card_fee(card, profile=None):
    return by_key(cost_lines(card, profile or SpendingProfile()))["card_fee"]


WS_WAIVERS = (("assets_100k", 20), ("direct_deposit_4k", 20))


def test_annual_fee(make_card):
    line = card_fee(make_card(card_fee=fee(120)))
    assert (line.kind, line.year1, line.year2_plus) == ("fee", Decimal(-120), Decimal(-120))


def test_first_year_waived(make_card):
    line = card_fee(make_card(card_fee=fee(120, first_year_waived=True)))
    assert line.year1 == 0
    assert line.year2_plus == Decimal(-120)


def test_monthly_fee(make_card):
    line = card_fee(make_card(card_fee=fee(20, "monthly")))
    assert (line.year1, line.year2_plus) == (Decimal(-240), Decimal(-240))


def test_full_waiver_met(make_card):
    card = make_card(card_fee=fee(20, "monthly", waivers=WS_WAIVERS[:1]))
    line = card_fee(card, SpendingProfile(fee_waivers_met={"assets_100k"}))
    assert (line.year1, line.year2_plus) == (0, 0)


def test_two_waivers_met_do_not_stack(make_card):
    card = make_card(card_fee=fee(20, "monthly", waivers=WS_WAIVERS))
    profile = SpendingProfile(fee_waivers_met={"assets_100k", "direct_deposit_4k"})
    line = card_fee(card, profile)
    assert (line.year1, line.year2_plus) == (0, 0)


def test_partial_waiver(make_card):
    card = make_card(card_fee=fee(20, "monthly", waivers=(("half", 10),)))
    line = card_fee(card, SpendingProfile(fee_waivers_met={"half"}))
    assert (line.year1, line.year2_plus) == (Decimal(-120), Decimal(-120))


def test_additional_cards_ignore_first_year_waiver(make_card):
    card = make_card(card_fee=fee(139, additional=50, first_year_waived=True))
    lines = by_key(cost_lines(card, SpendingProfile(additional_cards=2)))
    extra = lines["additional_cards"]
    assert (extra.kind, extra.year1, extra.year2_plus) == ("fee", Decimal(-100), Decimal(-100))
    assert lines["card_fee"].year1 == 0


def test_no_additional_cards_line_without_extra_cards(make_card):
    card = make_card(card_fee=fee(139, additional=50))
    assert set(by_key(cost_lines(card, SpendingProfile()))) == {"card_fee"}


def test_fx_fee(make_card):
    fees = {**BASE_CARD["fees"], "fx_fee_percent": "2.5"}
    lines = by_key(cost_lines(make_card(fees=fees), spend(foreign_currency=300)))
    line = lines["fx_fee"]
    assert (line.kind, line.year1, line.year2_plus) == ("fx_fee", Decimal(-90), Decimal(-90))


def test_no_fx_line_at_zero_percent(make_card):
    assert "fx_fee" not in by_key(cost_lines(make_card(), spend(foreign_currency=300)))


def test_interest(make_card):
    fees = {**BASE_CARD["fees"], "purchase_apr": "20.99"}
    profile = SpendingProfile(carried_balance=Decimal(1000))
    line = by_key(cost_lines(make_card(fees=fees), profile))["interest"]
    assert (line.kind, line.basis) == ("interest", "user_given")
    assert (line.year1, line.year2_plus) == (Decimal("-209.90"), Decimal("-209.90"))


def perk(pid, low, high, confirm):
    return {
        "id": pid,
        "name": pid.replace("_", " "),
        "description": "test perk",
        "value_if_used": {"low": low, "high": high},
        "requires_user_confirmation": confirm,
    }


def test_perk_counted_only_when_confirmed(make_card):
    card = make_card(perks=[perk("lounge_passes", 0, 80, True)])
    assert perk_lines(card, SpendingProfile()) == []
    [line] = perk_lines(card, SpendingProfile(perks_used={"lounge_passes"}))
    assert (line.key, line.kind, line.basis) == ("perk:lounge_passes", "perk", "assumption")
    expected = MoneyRange(low=Decimal(0), mid=Decimal(40), high=Decimal(80))
    assert (line.year1, line.year2_plus) == (expected, expected)


def test_perk_without_confirmation_always_counts(make_card):
    card = make_card(perks=[perk("insurance", 0, 0, False)])
    [line] = perk_lines(card, SpendingProfile())
    assert line.year1 == MoneyRange.flat(Decimal(0))


def test_unknown_perk_and_waiver_ids_are_ignored(make_card):
    card = make_card(
        card_fee=fee(20, "monthly", waivers=WS_WAIVERS),
        perks=[perk("lounge_passes", 0, 80, True)],
    )
    profile = SpendingProfile(perks_used={"nope"}, fee_waivers_met={"nope"})
    assert perk_lines(card, profile) == []
    assert card_fee(card, profile).year2_plus == Decimal(-240)
