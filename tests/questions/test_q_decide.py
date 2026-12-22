"""Task 4: deciding the next question, or stopping with a verdict."""

from decimal import Decimal

from q_helpers import TODAY, make_card, model_for

from ccva.questions import Answers, Decision, decide, next_question
from ccva.questions.decide import choose_driver
from ccva.questions.evaluate import typical_values
from ccva.questions.value_range import Swing

AVION = "rbc_avion_visa_infinite"
PREFERRED = "rbc_cash_back_preferred_world_elite_mastercard"


def _swing(driver, low, high):
    return Swing(driver=driver, v_low=Decimal(low), v_high=Decimal(high))


def _drivers(real_models, n):
    return real_models[AVION].drivers[:n]


def test_choose_prefers_crossing_over_bigger_swing(real_models):
    a, b = _drivers(real_models, 2)
    swings = [_swing(b, 100, 400), _swing(a, -10, 5)]
    assert choose_driver(swings, swings, {a.id, b.id}) == a


def test_choose_largest_swing_when_none_crosses(real_models):
    a, b = _drivers(real_models, 2)
    swings = [_swing(a, 10, 20), _swing(b, 10, 90)]
    assert choose_driver(swings, swings, {a.id, b.id}) == b


def test_choose_tie_goes_to_first(real_models):
    a, b = _drivers(real_models, 2)
    swings = [_swing(a, -5, 5), _swing(b, -5, 5)]
    assert choose_driver(swings, swings, {a.id, b.id}) == a


def test_choose_skips_not_askable(real_models):
    a, b = _drivers(real_models, 2)
    swings = [_swing(a, -5, 50), _swing(b, 10, 20)]
    assert choose_driver(swings, swings, {b.id}) == b
    assert choose_driver(swings[:1], swings[:1], set()) is None


def test_clear_worth_it_before_any_question():
    card = make_card(fees={"fx_fee_percent": 0, "purchase_apr": 0, "cash_advance_apr": 22})
    # worst: everything_else low 400 x 12 x 1 % = 48 > 0 (APR 0, so the balance costs nothing)
    m = model_for(card)
    d = decide(card, m, _all_dont_know(m), 0, TODAY)
    assert (d.status, d.driver, d.value_range.low) == ("worth_it", None, Decimal("48.00"))


def test_clear_not_worth_it_before_any_question():
    rule = {
        "category": "everything_else",
        "rate": 0,
        "rate_unit": "percent",
        "cap": None,
        "rate_after_cap": None,
    }
    fee = {
        "amount": 100,
        "period": "annual",
        "additional_card": 0,
        "first_year_waived": False,
        "waivers": [],
    }
    card = make_card(earn_rules=[rule], card_fee=fee)
    # best: nothing earned, balance 0, fee 100 -> -100
    m = model_for(card)
    d = decide(card, m, _all_dont_know(m), 0, TODAY)
    assert (d.status, d.driver, d.value_range.high) == ("not_worth_it", None, Decimal("-100.00"))


def test_real_cards_ask_balance_first(real_cards, real_models):
    for card_id, card in real_cards.items():
        d = decide(card, real_models[card_id], Answers(), 0, TODAY)
        assert (d.status, d.driver.id) == ("ask", "carried_balance"), card_id


def test_one_driver_decides(real_cards, real_models):
    # Avion, all known except travel and everything_else (balance 0, foreign 0, perks no,
    # redemption mid, no extra cards). Hand-worked at 1 cent a point, fee 120:
    # everything_else low 400 -> 7,050 points -> -49.50; high 7,800 -> 838.50 (crosses).
    # travel 0 -> 153.60; 1,000 -> 303.60 (does not cross).
    m = real_models[AVION]
    known = {
        "carried_balance": Decimal(0),
        "spend:foreign_currency": Decimal(0),
        "perk:dashpass": Decimal(0),
        "perk:petro_canada_savings": Decimal(0),
        "redemption_style": typical_values(m)["redemption_style"],
        "additional_cards": Decimal(0),
    }
    d = decide(real_cards[AVION], m, Answers(known=known), 6, TODAY)
    assert (d.status, d.driver.id) == ("ask", "spend:everything_else")


def _all_dont_know(model):
    return Answers(dont_know=frozenset(d.id for d in model.drivers))


def _play_dont_know(card, model):
    """Answer "don't know" to every question until the decision stops."""
    asked_ids = []
    answers = Answers()
    while True:
        d = decide(card, model, answers, len(asked_ids), TODAY)
        if d.status != "ask":
            return d, asked_ids
        asked_ids.append(d.driver.id)
        answers = Answers(dont_know=answers.dont_know | {d.driver.id})


def test_preferred_dont_know_asks_all_thirteen(real_cards, real_models):
    assert len(real_models[PREFERRED].drivers) == 13
    d, asked_ids = _play_dont_know(real_cards[PREFERRED], real_models[PREFERRED])
    assert d.status == "depends" and len(asked_ids) == len(set(asked_ids)) == 13


def test_dont_know_never_asked_again(real_cards, real_models):
    answers = Answers(dont_know=frozenset({"carried_balance"}))
    d = decide(real_cards[AVION], real_models[AVION], answers, 1, TODAY)
    assert d.status == "ask" and d.driver.id != "carried_balance"
    # it still counts in the range: worst case includes the 5,000 balance
    assert d.value_range.low == Decimal("-1535.50")


def test_all_answered_never_asks(real_cards, real_models):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        known = typical_values(m)
        for drv in m.drivers:
            if drv.kind in ("perk_use", "fee_waiver"):
                known[drv.id] = Decimal(0)
            if drv.kind == "welcome_offer":
                known[drv.id] = Decimal(1)
        d = decide(card, m, Answers(known=known), 0, TODAY)
        assert d.status in ("worth_it", "not_worth_it"), card_id
        assert d.value_range.low == d.value_range.mid == d.value_range.high


def test_nothing_askable_is_depends(real_cards, real_models):
    m = real_models[AVION]
    answers = Answers(dont_know=frozenset(d.id for d in m.drivers))
    d = decide(real_cards[AVION], m, answers, 0, TODAY)
    assert (d.status, d.driver) == ("depends", None)
    assert d.value_range.low < 0 < d.value_range.high


def test_next_question_matches_decide(real_cards, real_models):
    card, m = real_cards[AVION], real_models[AVION]
    assert next_question(card, m, Answers(), 0, TODAY).id == "carried_balance"
    assert next_question(card, m, _all_dont_know(m), 30, TODAY) is None


def test_decision_is_frozen(real_cards, real_models):
    d = decide(real_cards[AVION], real_models[AVION], Answers(), 0, TODAY)
    assert isinstance(d, Decision)
    try:
        d.status = "depends"
    except Exception:
        return
    raise AssertionError("Decision should be frozen")


def test_zero_swing_driver_is_asked(real_cards, real_models):
    # Wealthsimple: foreign spend earns 0 % and has no FX fee, so its swing is exactly 0.
    # It is still asked: its typical value would otherwise be a figure made up about the person.
    ws = "wealthsimple_visa_infinite_plus"
    m = real_models[ws]
    others = frozenset(d.id for d in m.drivers if d.id != "spend:foreign_currency")
    d = decide(real_cards[ws], m, Answers(dont_know=others), 12, TODAY)
    assert (d.status, d.driver.id) == ("ask", "spend:foreign_currency")


def test_certain_verdict_keeps_asking():
    # the clear worth-it card: certain before any answer, but questions are left
    card = make_card(fees={"fx_fee_percent": 0, "purchase_apr": 0, "cash_advance_apr": 22})
    m = model_for(card)
    d = decide(card, m, Answers(), 20, TODAY)
    assert d.status == "ask" and d.driver is not None


def test_choose_zero_swings_last_in_model_order(real_models):
    a, b = _drivers(real_models, 2)
    zero = [_swing(a, 7, 7), _swing(b, 7, 7)]
    assert choose_driver(zero, zero, {a.id, b.id}) == a
    assert choose_driver(zero, zero, {b.id}) == b
    mixed = [_swing(a, 0, 0), _swing(b, 10, 20)]
    assert choose_driver(mixed, mixed, {a.id, b.id}) == b


def test_order_uses_larger_year(real_models):
    a, b = _drivers(real_models, 2)
    year1 = [_swing(a, 100, 400), _swing(b, 100, 200)]
    year2 = [_swing(a, 100, 110), _swing(b, 100, 200)]
    assert choose_driver(year1, year2, {a.id, b.id}) == a


def test_crossing_uses_year2(real_models):
    a, b = _drivers(real_models, 2)
    year1 = [_swing(a, 100, 900), _swing(b, -50, 50)]
    year2 = [_swing(a, -5, 5), _swing(b, 100, 200)]
    assert choose_driver(year1, year2, {a.id, b.id}) == a


def _answer(d):
    if d.kind == "welcome_offer":
        return Decimal(1)
    if d.kind in ("perk_use", "fee_waiver"):
        return Decimal(0)
    return d.plausible_range.typical


def _play_answers(card, model, known=None):
    """Answer every question with a plain value until the decision stops."""
    asked_ids = []
    known = dict(known or {})
    while True:
        d = decide(card, model, Answers(known=known), len(asked_ids), TODAY)
        if d.status != "ask":
            return d, asked_ids
        asked_ids.append(d.driver.id)
        known[d.driver.id] = _answer(d.driver)


def test_clear_verdict_still_asks(real_cards, real_models):
    card, m = real_cards[AVION], real_models[AVION]
    known = {
        "spend:everything_else": Decimal(7000),
        "carried_balance": Decimal(0),
        "spend:foreign_currency": Decimal(0),
        "redemption_style": typical_values(m)["redemption_style"],
    }
    d = decide(card, m, Answers(known=known), 4, TODAY)
    assert d.value_range.low > 0
    assert d.status == "ask"


def test_stops_only_when_all_answered(real_cards, real_models):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        d, asked_ids = _play_answers(card, m)
        assert d.status != "ask", card_id
        assert sorted(asked_ids) == sorted(x.id for x in m.drivers), card_id


def test_swing_zero_driver_asked_last(real_cards, real_models):
    ws = "wealthsimple_visa_infinite_plus"
    _, asked_ids = _play_answers(real_cards[ws], real_models[ws])
    assert asked_ids[-1] == "spend:foreign_currency"


def test_welcome_offer_is_asked(real_cards, real_models):
    _, asked_ids = _play_answers(real_cards[AVION], real_models[AVION])
    assert "welcome_offer" in asked_ids


# --- review finding #1: the verdict and the headline range use the same perk values -------

from ccva.questions import result_range  # noqa: E402


def _avion_dashpass_case():
    # The reviewer's case: DashPass used, everyday spending unknown. At the perks' midpoint
    # the worst case is +52.23; with DashPass at its low value ($0) it is -7.77.
    known = {
        "carried_balance": 0,
        "redemption_style": "2.33",
        "spend:travel": 150,
        "spend:foreign_currency": 100,
        "additional_cards": 1,
        "perk:dashpass": 1,
        "perk:petro_canada_savings": 0,
        "welcome_offer": 1,
    }
    return Answers(
        known={k: Decimal(v) for k, v in known.items()},
        dont_know=frozenset({"spend:everything_else"}),
    )


def test_verdict_counts_perks_at_their_cautious_value(real_cards, real_models):
    d = decide(real_cards[AVION], real_models[AVION], _avion_dashpass_case(), 1, TODAY)
    assert d.value_range.low == Decimal("-7.77")
    assert d.status == "depends"


def _states(model):
    yield Answers()
    yield Answers(known={"carried_balance": Decimal(0)})
    known = {"carried_balance": Decimal(0)}
    for d in model.drivers:
        if d.kind in ("perk_use", "fee_waiver", "welcome_offer"):
            known[d.id] = Decimal(1)
    yield Answers(known=known)


def test_verdict_range_is_the_headline_year2_range(real_cards, real_models):
    for card_id, card in real_cards.items():
        m = real_models[card_id]
        for answers in _states(m):
            d = decide(card, m, answers, 1, TODAY)
            assert d.value_range == result_range(card, m, answers, TODAY, "year2_plus"), card_id
