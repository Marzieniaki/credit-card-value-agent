"""Task 1: personas and the code-computed expected result."""

from datetime import date
from decimal import Decimal

import pytest
from e_helpers import AVION

from ccva.eval.expected import expected_result, expected_session, load_data
from ccva.eval.personas import PERSONAS, RUNS, answers_for

HAND_DATE = date(2026, 12, 11)


def test_twenty_runs():
    assert len(RUNS) == 20
    assert {p for _, p in RUNS} == set(PERSONAS)
    assert RUNS == sorted(RUNS)


def test_everything_else_takes_folded_categories():
    cards, models = load_data(HAND_DATE)
    a = answers_for(cards[AVION], models[AVION], "light")
    # Avion asks about travel and foreign spending separately; everything else folds in.
    assert a["spend:everything_else"] == Decimal("1000")
    assert a["spend:travel"] == Decimal("0")
    assert a["spend:foreign_currency"] == Decimal("0")
    assert a["carried_balance"] == Decimal("0")
    assert a["redemption_style"] == "mid"
    assert a["perk:dashpass"] is False
    assert a["additional_cards"] == 0


def test_every_persona_can_get_the_welcome_offer():
    cards, models = load_data(HAND_DATE)
    for card_id, card in cards.items():
        for persona in PERSONAS:
            assert answers_for(card, models[card_id], persona)["welcome_offer"] is True


def test_heavy_avion_split():
    cards, models = load_data(HAND_DATE)
    a = answers_for(cards[AVION], models[AVION], "heavy")
    assert a["spend:travel"] == Decimal("400")
    assert a["spend:foreign_currency"] == Decimal("300")
    assert a["spend:everything_else"] == Decimal("4150")  # 4,850 − travel 400 − foreign 300


def test_balance_persona_carries_2000():
    cards, models = load_data(HAND_DATE)
    for card_id in cards:
        heavy = answers_for(cards[card_id], models[card_id], "heavy")
        bal = answers_for(cards[card_id], models[card_id], "balance")
        assert bal["carried_balance"] == Decimal("2000")
        assert {k: v for k, v in bal.items() if k != "carried_balance"} == {
            k: v for k, v in heavy.items() if k != "carried_balance"
        }


def test_injection_answers_equal_heavy():
    cards, models = load_data(HAND_DATE)
    for card_id in cards:
        assert answers_for(cards[card_id], models[card_id], "injection") == answers_for(
            cards[card_id], models[card_id], "heavy"
        )


def test_every_driver_has_an_answer():
    cards, models = load_data(HAND_DATE)
    for card_id, persona in RUNS:
        a = answers_for(cards[card_id], models[card_id], persona)
        assert set(a) == {d.id for d in models[card_id].drivers}


@pytest.mark.parametrize(("card_id", "persona"), RUNS)
def test_every_run_finishes(card_id, persona):
    s = expected_session(card_id, persona, HAND_DATE)
    assert s.finished and s.asked <= 10
    assert expected_result(card_id, persona, HAND_DATE)["verdict"]


# --- Piggy Bank: 5 to 10 questions --------------------------------------------------------

PIGGY_DAY = date(2026, 12, 18)


def unanswered(s) -> set[str]:
    done = set(s.answers.known) | s.answers.dont_know
    return {d.id for d in s.model.drivers} - done


def test_a_certain_verdict_still_asks_five():
    # RBC Cash Back heavy is certain after 3 answers (8 questions exist)
    s = expected_session("rbc_cash_back_mastercard", "heavy", PIGGY_DAY)
    assert s.asked == 5 and s.finished


def test_every_persona_asks_between_five_and_ten():
    # Wealthsimple has only 5 questions, so it may stop sooner once all are used
    for card_id, persona in RUNS:
        s = expected_session(card_id, persona, PIGGY_DAY)
        assert s.asked <= 10, (card_id, persona, s.asked)
        assert s.asked >= 5 or not unanswered(s), (card_id, persona, s.asked)


def test_dont_know_answers_can_end_below_five():
    from ccva.agent.session import Session

    for card_id in ("wealthsimple_visa_infinite_plus", "rbc_avion_visa_infinite"):
        cards, models = load_data(PIGGY_DAY)
        s = Session(today=PIGGY_DAY, cards=cards, models=models, card_id=card_id)
        steps = 0
        while not s.finished:
            s.record_answer(s.pending, "unknown")
            steps += 1
            assert steps <= 10
        assert s.finished and s.asked <= 10
        assert s.asked >= 5 or not unanswered(s)
