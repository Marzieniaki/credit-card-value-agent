"""Phase 5 Task 2: the session holds the state and enforces the strict interview."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from a_helpers import AVION, PREFERRED, session_for

from ccva.agent.session import AgentError
from ccva.questions import MAX_QUESTIONS


def test_open_card_returns_first_question():
    s = session_for()
    out = s.open_card(AVION)
    assert out["next"]["driver_id"] == "carried_balance"
    assert s.pending == "carried_balance"
    assert out["card"]["id"] == AVION
    assert {d["id"] for d in out["drivers"]} >= {"carried_balance", "perk:dashpass"}
    assert set(out["drivers"][0]) == {"id", "question", "unit", "plausible_range"}


def test_open_unknown_card():
    with pytest.raises(AgentError, match="no_such_card"):
        session_for().open_card("no_such_card")


def test_open_stale_card():
    s = session_for(today=date(2026, 12, 11) + timedelta(days=200))
    with pytest.raises(AgentError, match="2026-12-11"):
        s.open_card(AVION)
    assert s.card_id is None


def test_open_second_card():
    s = session_for(AVION)
    with pytest.raises(AgentError, match="one card"):
        s.open_card(PREFERRED)


def test_open_same_card_again_returns_current_question():
    s = session_for(AVION)
    assert s.open_card(AVION)["next"]["driver_id"] == "carried_balance"
    assert s.asked == 0


def test_constructor_opens_card():
    s = session_for(AVION)
    assert s.card_id == AVION and s.pending == "carried_balance"


def test_record_before_card_opened():
    with pytest.raises(AgentError, match="No card"):
        session_for().record_answer("carried_balance", 0)


def test_record_non_pending():
    s = session_for(AVION)
    with pytest.raises(AgentError, match="carried_balance"):
        s.record_answer("spend:travel", 100)
    assert s.asked == 0 and s.answers.known == {}


@pytest.mark.parametrize(
    "value,form",
    [
        ("500", "a number"),
        (True, "a number"),
        (-5, "a number"),
        (float("nan"), "a number"),
        (float("inf"), "a number"),
    ],
)
def test_bad_dollar_values(value, form):
    s = session_for(AVION)
    with pytest.raises(AgentError, match=form):
        s.record_answer("carried_balance", value)
    assert s.asked == 0


def typical_answer(s, driver_id):
    d = next(d for d in s.models[s.card_id].drivers if d.id == driver_id)
    unit = d.plausible_range.unit
    if unit == "chance":
        return False
    if unit == "cents_per_point":
        return "mid"
    if unit == "cards":
        return int(d.plausible_range.typical)
    return float(d.plausible_range.typical)


@pytest.mark.parametrize(
    "driver_id,value,form",
    [
        ("perk:dashpass", "yes", "true"),
        ("perk:dashpass", 1, "true"),
        ("redemption_style", "medium", '"low", "mid", "high"'),
        ("additional_cards", 1.5, "whole number"),
        ("additional_cards", 11, "whole number"),
    ],
)
def test_bad_values_by_unit(driver_id, value, form):
    s = session_for(AVION)
    s.pending = driver_id  # put the question in front directly: the path to it varies
    with pytest.raises(AgentError, match=form):
        s.record_answer(driver_id, value)
    assert s.asked == 0 and s.answers.known == {}


@pytest.mark.parametrize(
    "driver_id,value,stored",
    [
        ("perk:dashpass", True, "1"),
        ("perk:dashpass", False, "0"),
        ("redemption_style", "high", "2.33"),
        ("additional_cards", 2, "2"),
        ("spend:travel", 150.5, "150.5"),
    ],
)
def test_good_values_by_unit(driver_id, value, stored):
    s = session_for(AVION)
    s.pending = driver_id
    s.record_answer(driver_id, value)
    assert s.answers.known[driver_id] == Decimal(stored)


def test_redemption_question_explains_levels():
    form = session_for(AVION).question("redemption_style")["answer_form"]
    assert "2.33" in form and "Air Travel Redemption Schedule" in form


def test_unknown_counts_as_asked():
    s = session_for(AVION)
    out = s.record_answer("carried_balance", "unknown")
    assert s.asked == 1
    assert "carried_balance" in s.answers.dont_know
    assert "next" in out or "stop" in out


def test_never_more_than_eight_questions():
    s = session_for(PREFERRED)
    s.record_answer("carried_balance", 0)
    while not s.finished:
        s.record_answer(s.pending, "unknown")
    assert s.asked <= MAX_QUESTIONS
    assert s.pending is None


def test_record_after_finished():
    s = session_for(AVION)
    while not s.finished:
        s.record_answer(s.pending, typical_answer(s, s.pending))
    with pytest.raises(AgentError, match="restart"):
        s.record_answer("carried_balance", 0)


def test_balance_rule_fires():
    s = session_for(AVION)
    out = s.record_answer("carried_balance", "unknown")
    while "next" in out:
        out = s.record_answer(s.pending, typical_answer(s, s.pending))
    assert out["stop"]["verdict"] == "worth_it_if_paid_in_full"
    assert s.conditional and s.finished and s.asked <= MAX_QUESTIONS
    assert set(out["stop"]["value_range"]) == {"low", "mid", "high"}


def test_stop_payload():
    s = session_for(AVION)
    out = s.record_answer("carried_balance", 0)
    while "next" in out:
        out = s.record_answer(s.pending, typical_answer(s, s.pending))
    assert out["stop"]["verdict"] in ("worth_it", "not_worth_it", "depends")
    assert out["stop"]["questions_asked"] == s.asked
