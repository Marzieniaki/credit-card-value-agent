"""Task 2: valuing a set of answers, with expected value over yes/no chances."""

from decimal import Decimal

import pytest
from q_helpers import TODAY

from ccva.calculator import calculate
from ccva.questions.evaluate import profile_for, typical_values, value_at

AVION = "rbc_avion_visa_infinite"
WS = "wealthsimple_visa_infinite_plus"
NO_PERKS = {"perk:dashpass": Decimal(0), "perk:petro_canada_savings": Decimal(0)}


def test_typical_values(real_models):
    m = real_models[AVION]
    values = typical_values(m)
    assert set(values) == {d.id for d in m.drivers}
    assert values["spend:everything_else"] == Decimal(2280)
    assert values["perk:dashpass"] == Decimal("0.4")


def test_avion_typical_with_perks_no(real_cards, real_models):
    # travel 22.50 + everything else 285.60 - fee 120 - FX fee 30
    v = typical_values(real_models[AVION]) | NO_PERKS
    assert value_at(real_cards[AVION], real_models[AVION], v, TODAY) == Decimal("158.10")


def test_avion_typical_is_expected_value(real_cards, real_models):
    # 158.10 + 0.4 x 60 + 0.45 x 22.50 = 192.225 -> 192.23
    v = typical_values(real_models[AVION])
    assert value_at(real_cards[AVION], real_models[AVION], v, TODAY) == Decimal("192.23")


def test_avion_perks_yes(real_cards, real_models):
    # 158.10 + 60 + 22.50
    v = typical_values(real_models[AVION]) | {k: Decimal(1) for k in NO_PERKS}
    assert value_at(real_cards[AVION], real_models[AVION], v, TODAY) == Decimal("240.60")


def test_wealthsimple_waivers_are_not_additive(real_cards, real_models):
    # 2,430 a month at 2 % = 583.20 a year; fee 240 a year.
    # none met: 343.20; either or both met: 583.20; each at 0.5:
    # 0.25 x 343.20 + 0.75 x 583.20 = 523.20
    m = real_models[WS]
    half = Decimal("0.5")
    v = typical_values(m) | {"waiver:assets_100k": half, "waiver:direct_deposit_4k": half}
    assert value_at(real_cards[WS], m, v, TODAY) == Decimal("523.20")
    for a, b, expected in [(0, 0, "343.20"), (1, 0, "583.20"), (0, 1, "583.20"), (1, 1, "583.20")]:
        v = typical_values(m) | {
            "waiver:assets_100k": Decimal(a),
            "waiver:direct_deposit_4k": Decimal(b),
        }
        assert value_at(real_cards[WS], m, v, TODAY) == Decimal(expected)


def test_profile_for_maps_every_kind(real_cards, real_models):
    m = real_models[AVION]
    high_cents = real_cards[AVION].points_program.cents_per_point.high
    v = typical_values(m) | {
        "perk:dashpass": Decimal(1),
        "perk:petro_canada_savings": Decimal(0),
        "redemption_style": high_cents,
        "additional_cards": Decimal(2),
        "carried_balance": Decimal(700),
        "welcome_offer": Decimal(1),
    }
    p = profile_for(m, v)
    assert p.monthly_spend == {
        "travel": Decimal(150),
        "everything_else": Decimal(2280),
        "foreign_currency": Decimal(100),
    }
    assert p.perks_used == frozenset({"dashpass"})
    assert (p.redemption_style, p.additional_cards, p.carried_balance) == ("high", 2, 700)


def test_profile_for_waivers(real_models):
    m = real_models[WS]
    v = typical_values(m) | {"waiver:assets_100k": Decimal(1), "waiver:direct_deposit_4k": 0}
    v |= {"welcome_offer": Decimal(1)}
    assert profile_for(m, v).fee_waivers_met == frozenset({"assets_100k"})


def test_profile_for_welcome_offer(real_models):
    m = real_models[AVION]
    v = typical_values(m) | {"perk:dashpass": 0, "perk:petro_canada_savings": 0}
    assert profile_for(m, v | {"welcome_offer": Decimal(0)}).welcome_offer_eligible is False
    assert profile_for(m, v | {"welcome_offer": Decimal(1)}).welcome_offer_eligible is True


def test_profile_for_rejects_a_fractional_yes_no(real_models):
    with pytest.raises(ValueError):
        profile_for(real_models[AVION], typical_values(real_models[AVION]))


def test_matches_calculator_when_all_answered(real_cards, real_models):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        v = typical_values(m)
        for d in m.drivers:
            if d.kind in ("perk_use", "fee_waiver", "welcome_offer"):
                v[d.id] = Decimal(1)
            if d.kind == "redemption_style":
                v[d.id] = d.plausible_range.low
        expected = calculate(card, profile_for(m, v), TODAY).year2_plus.mid
        assert value_at(card, m, v, TODAY) == expected, card_id
