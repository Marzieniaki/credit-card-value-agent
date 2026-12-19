"""Phase 5 Task 1: ranges per year and calculator level, for the agent's result."""

from decimal import Decimal

import pytest
from q_helpers import TODAY, brute_force_range

from ccva.questions import result_range
from ccva.questions.answers import Answers
from ccva.questions.value_range import net_value_range

AVION = "rbc_avion_visa_infinite"
WS = "wealthsimple_visa_infinite_plus"

# The spec's worked example: everything answered except the two perks.
AVION_ANSWERS = Answers(
    known={
        "carried_balance": Decimal(0),
        "spend:travel": Decimal(150),
        "spend:everything_else": Decimal(2280),
        "spend:foreign_currency": Decimal(100),
        "redemption_style": Decimal(1),
        "additional_cards": Decimal(0),
        "welcome_offer": Decimal(1),
    }
)


def _triple(r):
    return (r.low, r.mid, r.high)


def test_avion_worked_example_year2(real_cards, real_models):
    # low: no perks 158.10; high: 158.10 + 120 + 45 = 323.10;
    # mid: 158.10 + 0.4 x 60 + 0.45 x 22.50 = 192.225 -> 192.23
    r = result_range(real_cards[AVION], real_models[AVION], AVION_ANSWERS, TODAY, "year2_plus")
    assert _triple(r) == (Decimal("158.10"), Decimal("192.23"), Decimal("323.10"))


def test_avion_worked_example_year1(real_cards, real_models):
    # year 2+ plus the 55,000-point welcome bonus ($550)
    r = result_range(real_cards[AVION], real_models[AVION], AVION_ANSWERS, TODAY, "year1")
    assert _triple(r) == (Decimal("708.10"), Decimal("742.23"), Decimal("873.10"))


def _answers(model, state: str) -> Answers:
    if state == "none":
        return Answers()
    known = {"carried_balance": Decimal(0)}
    if state == "balance_0_spend_known":
        for d in model.drivers:
            if d.kind in ("spend_category", "foreign_spend"):
                known[d.id] = d.plausible_range.typical
    return Answers(known=known)


@pytest.mark.parametrize("year", ["year1", "year2_plus"])
@pytest.mark.parametrize("state", ["none", "balance_0", "balance_0_spend_known"])
def test_result_range_referee(real_cards, real_models, year, state):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        answers = _answers(m, state)
        r = result_range(card, m, answers, TODAY, year)
        low, high = brute_force_range(card, m, answers, TODAY, year, "low", "high")
        assert (r.low, r.high) == (low, high), (card_id, year, state)
        assert r.low <= r.mid <= r.high


def test_net_value_range_is_the_year2_headline(real_cards, real_models):
    r = net_value_range(real_cards[AVION], real_models[AVION], Answers(), TODAY)
    assert _triple(r) == (Decimal("-1535.50"), Decimal("192.23"), Decimal("2575.38"))


def test_all_known_no_perks_is_one_number(real_cards, real_models):
    m = real_models[WS]
    known = {d.id: d.plausible_range.typical for d in m.drivers}
    known |= {"waiver:assets_100k": Decimal(0), "waiver:direct_deposit_4k": Decimal(0)}
    known |= {"welcome_offer": Decimal(1)}
    r = result_range(real_cards[WS], m, Answers(known=known), TODAY, "year2_plus")
    assert _triple(r) == (Decimal("343.20"),) * 3
