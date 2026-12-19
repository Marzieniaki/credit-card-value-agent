"""Task 3: worst case, best case and swings, checked against every combination."""

from decimal import Decimal

import pytest
from q_helpers import TODAY, brute_force_range

from ccva.questions.answers import Answers
from ccva.questions.evaluate import typical_values, value_at
from ccva.questions.value_range import Swing, driver_swings, net_value_range, unknown_drivers

AVION = "rbc_avion_visa_infinite"
CIBC = "cibc_aventura_visa_infinite"


def test_avion_no_answers_matches_hand_figures(real_cards, real_models):
    # worst: balance 5,000 at 20.99 % = 1,049.50; fee 120; 3 extra cards 150;
    # FX 2.5 % of 12,000 = 300; points 4,800 + 12,000 = 16,800 at 0.5 cents = 84 -> -1,535.50.
    # best: perks at their high value (120 + 45), points at the high level -> 2,575.38
    # (2,492.88 with the perks at their midpoint, 60 + 22.50, before review finding #1).
    r = net_value_range(real_cards[AVION], real_models[AVION], Answers(), TODAY)
    assert (r.low, r.high) == (Decimal("-1535.50"), Decimal("2575.38"))
    assert r.mid == Decimal("192.23")


def _answers(model, state: str) -> Answers:
    if state == "none":
        return Answers()
    known = {"carried_balance": Decimal(0)}
    if state == "balance_0_spend_known":
        for d in model.drivers:
            if d.kind in ("spend_category", "foreign_spend"):
                known[d.id] = d.plausible_range.typical
    return Answers(known=known)


@pytest.mark.parametrize("state", ["none", "balance_0", "balance_0_spend_known"])
def test_referee_agrees_on_all_cards(real_cards, real_models, state):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        answers = _answers(m, state)
        r = net_value_range(card, m, answers, TODAY)
        assert (r.low, r.high) == brute_force_range(card, m, answers, TODAY), card_id


def _all_answered(model) -> dict[str, Decimal]:
    values = typical_values(model)
    for d in model.drivers:
        if d.kind in ("perk_use", "fee_waiver", "welcome_offer"):
            values[d.id] = Decimal(1)
    return values


def test_all_answered_leaves_only_the_perk_value_spread(real_cards, real_models):
    # Every driver known: what remains is how much a used perk is worth (low/mid/high level).
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        values = _all_answered(m)
        r = net_value_range(card, m, Answers(known=values), TODAY)
        levels = [
            value_at(card, m, values, TODAY, "year2_plus", lv) for lv in ("low", "mid", "high")
        ]
        assert [r.low, r.mid, r.high] == levels, card_id


def test_all_answered_without_perks_collapses(real_cards, real_models):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        values = _all_answered(m)
        values |= {d.id: Decimal(0) for d in m.drivers if d.kind == "perk_use"}
        r = net_value_range(card, m, Answers(known=values), TODAY)
        assert r.low == r.mid == r.high == value_at(card, m, values, TODAY), card_id


def test_dont_know_yes_no_counts_as_no_in_mid(real_cards, real_models):
    card, m = real_cards[AVION], real_models[AVION]
    unsure = net_value_range(card, m, Answers(dont_know=frozenset({"perk:dashpass"})), TODAY)
    no = net_value_range(card, m, Answers(known={"perk:dashpass": Decimal(0)}), TODAY)
    assert unsure.mid == no.mid
    assert unsure.high >= no.mid


def test_answer_outside_plausible_range_moves_range(real_cards, real_models):
    card, m = real_cards[CIBC], real_models[CIBC]
    usual = net_value_range(card, m, Answers(known={"spend:grocery": Decimal(600)}), TODAY)
    big = net_value_range(card, m, Answers(known={"spend:grocery": Decimal(3000)}), TODAY)
    assert big.low > usual.low and big.high > usual.high


def test_dont_know_stays_in_range(real_cards, real_models):
    card, m = real_cards[AVION], real_models[AVION]
    known = {
        k: v for k, v in _all_answered(m).items() if k not in ("perk:dashpass", "redemption_style")
    }
    answers = Answers(known=known, dont_know=frozenset({"perk:dashpass", "redemption_style"}))
    r = net_value_range(card, m, answers, TODAY)
    style = next(d for d in m.drivers if d.id == "redemption_style").plausible_range
    worst = known | {"perk:dashpass": Decimal(0), "redemption_style": style.low}
    best = known | {"perk:dashpass": Decimal(1), "redemption_style": style.high}
    low = value_at(card, m, worst, TODAY, "year2_plus", "low")
    high = value_at(card, m, best, TODAY, "year2_plus", "high")
    assert (r.low, r.high) == (low, high)


def test_unknown_drivers_in_model_order(real_models):
    m = real_models[AVION]
    answers = Answers(known={"spend:travel": Decimal(10)}, dont_know=frozenset({"perk:dashpass"}))
    ids = [d.id for d in unknown_drivers(m, answers)]
    assert ids == [d.id for d in m.drivers if d.id != "spend:travel"]


def test_swings_only_for_unknowns(real_cards, real_models):
    m = real_models[AVION]
    answers = Answers(known={"carried_balance": Decimal(0)})
    swings = driver_swings(real_cards[AVION], m, answers, TODAY)
    assert [s.driver.id for s in swings] == [d.id for d in unknown_drivers(m, answers)]
    balance_free = {s.driver.id: s for s in swings}
    assert (
        balance_free["spend:everything_else"].v_high > balance_free["spend:everything_else"].v_low
    )


def test_swing_crosses_and_size(real_models):
    d = real_models[AVION].drivers[0]
    s = Swing(driver=d, v_low=Decimal(-10), v_high=Decimal(5))
    assert (s.crosses, s.size) == (True, Decimal(15))
    assert Swing(driver=d, v_low=Decimal(0), v_high=Decimal(5)).crosses is True
    assert Swing(driver=d, v_low=Decimal(1), v_high=Decimal(5)).crosses is False
    assert Swing(driver=d, v_low=Decimal(5), v_high=Decimal(-3)).size == Decimal(8)
