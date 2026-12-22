"""Task 2: build_drivers derives the full driver list from a card."""

from decimal import Decimal

from vm_helpers import make_card

from ccva.value_model.build import build_drivers
from ccva.value_model.models import Range
from ccva.value_model.ranges import BALANCE_RANGE, everything_else_range, spend_range

EXPECTED_IDS = {
    "cibc_aventura_visa_infinite": [
        "spend:grocery",
        "spend:gas",
        "spend:drugstore",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:airport_lounge_visits",
        "perk:nexus_rebate",
        "welcome_offer",
        "redemption_style",
        "additional_cards",
    ],
    "rbc_avion_visa_infinite": [
        "spend:travel",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:dashpass",
        "perk:petro_canada_savings",
        "welcome_offer",
        "redemption_style",
        "additional_cards",
    ],
    "rbc_cash_back_mastercard": [
        "spend:grocery",
        "spend:gas",
        "spend:transit",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:petro_canada_savings",
        "perk:dashpass",
        "welcome_offer",
    ],
    "rbc_cash_back_preferred_world_elite_mastercard": [
        "spend:grocery",
        "spend:dining",
        "spend:gas",
        "spend:transit",
        "spend:streaming",
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "perk:dashpass",
        "perk:petro_canada_savings",
        "perk:mastercard_travel_pass",
        "welcome_offer",
        "additional_cards",
    ],
    "wealthsimple_visa_infinite_plus": [
        "spend:everything_else",
        "spend:foreign_currency",
        "carried_balance",
        "waiver:assets_100k",
        "waiver:direct_deposit_4k",
        "welcome_offer",
    ],
}
CHOSEN = {
    "choose": 1,
    "options": ["dining", "gas"],
    "rate": 3,
    "rate_unit": "percent",
    "cap": None,
    "rate_after_cap": None,
}


def test_real_card_driver_ids(real_cards):
    assert set(EXPECTED_IDS) == set(real_cards)
    for card_id, ids in EXPECTED_IDS.items():
        assert [d.id for d in build_drivers(real_cards[card_id])] == ids, card_id


def test_kinds_refs_units(real_cards):
    card = real_cards["rbc_avion_visa_infinite"]
    by_id = {d.id: d for d in build_drivers(card)}
    foreign = by_id["spend:foreign_currency"]
    assert (foreign.kind, foreign.ref) == ("foreign_spend", "foreign_currency")
    assert foreign.plausible_range == spend_range("foreign_currency")
    travel = by_id["spend:travel"]
    assert (travel.kind, travel.ref, travel.plausible_range) == (
        "spend_category",
        "travel",
        spend_range("travel"),
    )
    balance = by_id["carried_balance"]
    assert (balance.kind, balance.ref, balance.plausible_range) == (
        "carried_balance",
        None,
        BALANCE_RANGE,
    )
    perk = by_id["perk:dashpass"]
    assert (perk.kind, perk.ref) == ("perk_use", "dashpass")
    assert perk.plausible_range == Range(low=0, typical=Decimal("0.5"), high=1, unit="chance")
    points = card.points_program.cents_per_point
    style = by_id["redemption_style"]
    assert (style.kind, style.ref) == ("redemption_style", None)
    assert (style.plausible_range.low, style.plausible_range.typical) == (points.low, points.mid)
    assert (style.plausible_range.high, style.plausible_range.unit) == (
        points.high,
        "cents_per_point",
    )
    extra = by_id["additional_cards"]
    assert (extra.kind, extra.ref) == ("additional_cards", None)
    assert extra.plausible_range == Range(low=0, typical=0, high=3, unit="cards")
    assert by_id["spend:everything_else"].plausible_range == everything_else_range(card)


def test_waiver_drivers(real_cards):
    by_id = {d.id: d for d in build_drivers(real_cards["wealthsimple_visa_infinite_plus"])}
    waiver = by_id["waiver:assets_100k"]
    assert (waiver.kind, waiver.ref, waiver.plausible_range.unit) == (
        "fee_waiver",
        "assets_100k",
        "chance",
    )


def test_wealthsimple_foreign_driver_comes_from_its_earn_rule(real_cards):
    card = real_cards["wealthsimple_visa_infinite_plus"]
    assert card.fees.fx_fee_percent == 0
    assert "spend:foreign_currency" in [d.id for d in build_drivers(card)]


def test_questions_start_blank(real_cards):
    assert all(d.question == "" for c in real_cards.values() for d in build_drivers(c))


def test_no_foreign_driver_without_fx_fee_or_foreign_rule():
    assert "spend:foreign_currency" not in [d.id for d in build_drivers(make_card())]


def test_fx_fee_alone_gives_a_foreign_driver():
    card = make_card(fees={"fx_fee_percent": 2.5, "purchase_apr": 20, "cash_advance_apr": 22})
    assert "spend:foreign_currency" in [d.id for d in build_drivers(card)]


def test_chosen_options_get_spend_drivers():
    card = make_card(chosen_categories=[CHOSEN])
    drivers = build_drivers(card)
    assert [d.id for d in drivers][:3] == ["spend:everything_else", "spend:dining", "spend:gas"]
    assert drivers[1].kind == "spend_category" and drivers[1].ref == "dining"


def test_cash_back_card_has_no_redemption_style_and_free_extra_cards_no_driver():
    ids = [d.id for d in build_drivers(make_card())]
    assert ids == ["spend:everything_else", "carried_balance"]


def test_perks_without_confirmation_get_no_driver(real_cards):
    ids = [d.id for d in build_drivers(real_cards["cibc_aventura_visa_infinite"])]
    assert "perk:insurance" not in ids


def test_options_shared_by_two_choices_get_one_driver():
    second = {**CHOSEN, "options": ["gas", "transit"]}
    card = make_card(chosen_categories=[CHOSEN, second])
    ids = [d.id for d in build_drivers(card)]
    assert ids[:4] == ["spend:everything_else", "spend:dining", "spend:gas", "spend:transit"]
    assert len(ids) == len(set(ids))
