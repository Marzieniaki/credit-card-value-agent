"""Phase 5 Task 2: the session holds the state and enforces the strict interview."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from a_helpers import AVION, PREFERRED, session_for

from ccva.agent.session import AgentError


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
    s.record_answer("carried_balance", "unknown")
    out = s.record_answer("carried_balance", "unknown")
    assert s.asked == 1
    assert "carried_balance" in s.answers.dont_know
    assert "next" in out or "stop" in out


def test_preferred_asks_every_driver():
    s = session_for(PREFERRED)
    s.record_answer("carried_balance", 0)
    while not s.finished:
        s.record_answer(s.pending, "unknown")
    assert s.asked == len(s.model.drivers) == 13
    assert s.pending is None


def test_record_after_finished():
    s = session_for(AVION)
    while not s.finished:
        s.record_answer(s.pending, typical_answer(s, s.pending))
    with pytest.raises(AgentError, match="restart"):
        s.record_answer("carried_balance", 0)


def test_balance_rule_fires():
    s = session_for(AVION)
    s.record_answer("carried_balance", "unknown")
    out = s.record_answer("carried_balance", "unknown")
    while "next" in out:
        out = s.record_answer(s.pending, typical_answer(s, s.pending))
    assert out["stop"]["verdict"] == "worth_it_if_paid_in_full"
    assert s.conditional and s.finished and s.asked == len(s.model.drivers)
    assert set(out["stop"]["value_range"]) == {"low", "mid", "high"}


def test_stop_payload():
    s = session_for(AVION)
    out = s.record_answer("carried_balance", 0)
    while "next" in out:
        out = s.record_answer(s.pending, typical_answer(s, s.pending))
    assert out["stop"]["verdict"] in ("worth_it", "not_worth_it", "depends")
    assert out["stop"]["questions_asked"] == s.asked


# --- "not sure": one bracket follow-up on dollar questions --------------------------------

TRAVEL = "spend:travel"


def at(card_id, driver_id):
    """A session answered with typical values until `driver_id` is the current question."""
    s = session_for(card_id)
    while s.pending != driver_id:
        s.record_answer(s.pending, typical_answer(s, s.pending))
    return s


def finish(s):
    while not s.finished:
        s.record_answer(s.pending, typical_answer(s, s.pending))
    return s


def test_unknown_on_dollar_question_opens_follow_up():
    s = at(AVION, TRAVEL)
    asked = s.asked
    out = s.record_answer(TRAVEL, "unknown")
    follow = out["follow_up"]
    assert follow["driver_id"] == TRAVEL
    assert [b["label"] for b in follow["brackets"]] == [
        "under $150",
        "$150 to $1,000",
        "over $1,000",
    ]
    assert [b["uses"] for b in follow["brackets"]] == ["75", "575", "1000"]
    assert '"under", "between", "over"' in follow["answer_form"]
    assert (s.asked, s.pending, s.follow_up, s.follow_ups) == (asked, TRAVEL, TRAVEL, [TRAVEL])
    assert TRAVEL not in s.answers.known and TRAVEL not in s.answers.dont_know


def test_bracket_answer_records_its_value():
    s = at(AVION, TRAVEL)
    asked = s.asked
    s.record_answer(TRAVEL, "unknown")
    out = s.record_answer(TRAVEL, "between")
    assert s.answers.known[TRAVEL] == Decimal(575)
    assert s.rough[TRAVEL].label == "$150 to $1,000"
    assert s.follow_up is None and s.asked == asked + 1
    assert "next" in out and s.pending != TRAVEL


def test_unknown_twice_records_dont_know():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    s.record_answer(TRAVEL, "unknown")
    assert TRAVEL in s.answers.dont_know and TRAVEL not in s.rough
    assert s.follow_up is None and s.follow_ups == [TRAVEL]


def test_number_during_follow_up_is_exact():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    s.record_answer(TRAVEL, 300)
    assert s.answers.known[TRAVEL] == Decimal(300)
    assert TRAVEL not in s.rough and s.follow_up is None


def test_follow_up_keeps_the_same_driver():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    with pytest.raises(AgentError, match=TRAVEL):
        s.record_answer("perk:dashpass", True)
    assert s.follow_up == TRAVEL and s.pending == TRAVEL


def test_unknown_on_yes_no_is_final():
    s = at(AVION, "perk:dashpass")
    out = s.record_answer("perk:dashpass", "unknown")
    assert "follow_up" not in out and s.follow_up is None
    assert "perk:dashpass" in s.answers.dont_know


def test_bracket_outside_follow_up_is_refused():
    s = at(AVION, TRAVEL)
    with pytest.raises(AgentError, match="follow-up"):
        s.record_answer(TRAVEL, "between")
    assert TRAVEL not in s.answers.known


def test_balance_unsure_twice_keeps_conditional():
    s = session_for(AVION)
    s.record_answer("carried_balance", "unknown")
    s.record_answer("carried_balance", "unknown")
    assert finish(s).conditional

    s = session_for(AVION)
    s.record_answer("carried_balance", "unknown")
    s.record_answer("carried_balance", "between")
    assert s.answers.known["carried_balance"] == Decimal(1250)
    assert not finish(s).conditional


def test_twelve_plus_drivers_finish():
    s = finish(session_for(PREFERRED))
    assert s.asked == len(s.model.drivers) == 13


def test_open_card_during_follow_up_repeats_it():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    assert s.open_card(AVION)["follow_up"]["driver_id"] == TRAVEL


def test_other_question_during_follow_up_names_the_follow_up():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    with pytest.raises(AgentError) as e:
        s.record_answer("carried_balance", 0)
    msg = str(e.value)
    assert "follow-up" in msg and TRAVEL in msg and '"under", "between", "over"' in msg


def test_bad_value_during_follow_up_keeps_answer_form_error():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    with pytest.raises(AgentError) as e:
        s.record_answer(TRAVEL, "lots")
    msg = str(e.value)
    assert "That question was not asked" not in msg
    assert f"{TRAVEL} expects" in msg and "Got 'lots'" in msg
