"""Phase 5 Task 2: the honest result built when the interview has finished."""

from datetime import date, timedelta

import pytest
from a_helpers import AVION, answered_session, data, finished_session, session_for

from ccva.agent.result import build_result
from ccva.agent.session import AgentError

WORKED = {
    "carried_balance": 0,
    "spend:travel": 150,
    "spend:everything_else": 2280,
    "spend:foreign_currency": 100,
    "redemption_style": 1,
    "additional_cards": 0,
    "welcome_offer": 1,
}


def test_avion_result_ranges():
    r = build_result(finished_session(AVION, WORKED))
    # the two perks are "not sure", which counts as no in the mid (high still shows "yes")
    assert r["ranges"]["year1"] == {"low": "708.10", "mid": "708.10", "high": "873.10"}
    assert r["ranges"]["year2_plus"] == {"low": "158.10", "mid": "158.10", "high": "323.10"}
    assert r["verdict"] == "worth_it"
    assert r["last_verified"] == "2026-12-11"
    assert r["sources"] and all(u.startswith("https://") for u in r["sources"])


def test_fill_in_assumptions_listed():
    r = build_result(finished_session(AVION, WORKED))
    perk_notes = [a for a in r["assumptions"] if "DashPass" in a or "Petro" in a]
    assert len(perk_notes) == 2
    assert all("weren't sure" in a and "as not used" in a for a in perk_notes)
    # the breakdown uses the fill-in profile: perks not used -> no perk lines with value
    assert r["breakdown"]["year2_plus"]["mid"] == "158.10"


def test_dont_know_assumption_wording():
    known = dict(WORKED)
    del known["spend:travel"]
    r = build_result(finished_session(AVION, known, dont_know=["spend:travel"]))
    assert any("typical $150 a month" in a and "weren't sure" in a for a in r["assumptions"])


def test_conditional_result():
    known = {k: v for k, v in WORKED.items() if k != "carried_balance"}
    s = finished_session(AVION, known, dont_know=["carried_balance"])
    s.conditional = True
    r = build_result(s)
    assert r["verdict"] == "worth_it_if_paid_in_full"
    assert r["if_paid_in_full"] is True
    assert r["ranges"]["year2_plus"]["low"] == "158.10"
    assert float(r["worst_case_with_balance"]) < 0
    assert any("pay your balance in full" in w for w in r["warnings"])


def test_aging_warning():
    s = finished_session(AVION, WORKED, today=date(2026, 12, 11) + timedelta(days=120))
    r = build_result(s)
    assert "Terms last checked on 2026-12-11; they may have changed." in r["warnings"]


def test_no_warnings_when_current_and_paid():
    assert build_result(finished_session(AVION, WORKED))["warnings"] == []


def test_balance_warning():
    r = build_result(finished_session(AVION, WORKED | {"carried_balance": 700}))
    assert "Interest usually outweighs any rewards." in r["warnings"]


def test_result_before_finished():
    with pytest.raises(AgentError, match="not finished"):
        build_result(session_for(AVION))


# --- labels for rough answers and "you weren't sure" --------------------------------------

TRAVEL = "spend:travel"


def test_bracket_note():
    r = build_result(answered_session(AVION, {TRAVEL: ["unknown", "between"]}))
    assert (
        "Monthly spend on travel: You said roughly $150 to $1,000 a month, so this uses $575."
        in r["assumptions"]
    )


def test_unsure_twice_note():
    r = build_result(answered_session(AVION, {TRAVEL: ["unknown", "unknown"]}))
    assert (
        "Monthly spend on travel: You weren't sure, so this uses a typical $150 a month."
        in r["assumptions"]
    )


def test_balance_bracket_note_has_no_a_month():
    r = build_result(answered_session(AVION, {"carried_balance": ["unknown", "under"]}))
    assert (
        "Balance carried after the due date: You said roughly under $500, so this uses $250."
        in r["assumptions"]
    )


def test_yes_no_unsure_note():
    r = build_result(answered_session(AVION, {"perk:dashpass": "unknown"}))
    assert (
        "You weren't sure, so this counts Complimentary DashPass as not used." in r["assumptions"]
    )


def test_welcome_unsure_note():
    r = build_result(answered_session(AVION, {"welcome_offer": "unknown"}))
    assert "You weren't sure, so the welcome bonus isn't counted." in r["assumptions"]
    assert not any(line["key"].startswith("bonus:") for line in r["breakdown"]["lines"])


def test_points_and_extra_cards_unsure_notes():
    unsure = {"redemption_style": "unknown", "additional_cards": "unknown"}
    notes = build_result(answered_session(AVION, unsure))["assumptions"]
    assert (
        "How points are redeemed: You weren't sure, so this uses the middle value, "
        "1 cents a point." in notes
    )
    assert "Extra cards: You weren't sure, so this uses 0 extra cards." in notes


def test_no_not_asked_text():
    cards, _ = data()
    for card_id in cards:
        r = build_result(answered_session(card_id))
        assert not any("not asked" in a for a in r["assumptions"]), card_id
        assert not any("weren't sure" in a or "roughly" in a for a in r["assumptions"]), card_id


def test_unanswered_driver_is_an_error():
    s = finished_session(AVION, WORKED)
    s.answers = s.answers.model_copy(update={"dont_know": frozenset()})
    with pytest.raises(AgentError, match="unanswered driver"):
        build_result(s)


EVERYDAY = "spend:everything_else"
FOREIGN = "spend:foreign_currency"
WEALTHSIMPLE = "wealthsimple_visa_infinite_plus"


def test_everyday_note_mentions_folded_foreign_spending():
    r = build_result(answered_session(AVION, {EVERYDAY: ["unknown", "unknown"], FOREIGN: 300}))
    assert (
        "Monthly spend on everything else: You weren't sure, so this uses a typical $2,280 a "
        "month. The table line also includes $300 a month of foreign spending." in r["assumptions"]
    )


def test_everyday_rough_note_mentions_folded_typical_foreign():
    unsure = {EVERYDAY: ["unknown", "between"], FOREIGN: ["unknown", "unknown"]}
    r = build_result(answered_session(AVION, unsure))
    note = next(a for a in r["assumptions"] if a.startswith("Monthly spend on everything else"))
    assert note.endswith("The table line also includes $100 a month of foreign spending.")


def test_no_foreign_sentence_when_foreign_is_zero():
    r = build_result(answered_session(AVION, {EVERYDAY: ["unknown", "unknown"], FOREIGN: 0}))
    assert not any("foreign spending" in a for a in r["assumptions"])


def test_no_foreign_sentence_when_card_earns_on_foreign():
    unsure = {EVERYDAY: ["unknown", "unknown"], FOREIGN: 300}
    r = build_result(answered_session(WEALTHSIMPLE, unsure))
    assert any(a.startswith("Monthly spend on everything else") for a in r["assumptions"])
    assert not any("table line also includes" in a for a in r["assumptions"])


def test_balance_unsure_twice_note_assumes_paid_in_full():
    r = build_result(answered_session(AVION, {"carried_balance": ["unknown", "unknown"]}))
    assert (
        "Balance carried after the due date: You weren't sure, so this assumes you pay your "
        "balance in full each month." in r["assumptions"]
    )
    assert not any("typical $0" in a for a in r["assumptions"])


def test_exact_everyday_answer_gets_no_foreign_sentence():
    r = build_result(answered_session(AVION, {EVERYDAY: 2000, FOREIGN: 300}))
    assert not any(a.startswith("Monthly spend on everything else") for a in r["assumptions"])
    assert not any("table line also includes" in a for a in r["assumptions"])


def test_balance_range_keeps_rough_note():
    r = build_result(answered_session(AVION, {"carried_balance": ["unknown", "between"]}))
    note = next(a for a in r["assumptions"] if a.startswith("Balance carried after the due date"))
    assert note.startswith("Balance carried after the due date: You said roughly ")
    assert "pay your balance in full" not in note
