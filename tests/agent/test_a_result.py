"""Phase 5 Task 2: the honest result built when the interview has finished."""

from datetime import date, timedelta

import pytest
from a_helpers import AVION, finished_session, session_for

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
    assert all("no" in a and "did not know" in a for a in perk_notes)
    # the breakdown uses the fill-in profile: perks not used -> no perk lines with value
    assert r["breakdown"]["year2_plus"]["mid"] == "158.10"


def test_dont_know_assumption_wording():
    known = dict(WORKED)
    del known["spend:travel"]
    r = build_result(finished_session(AVION, known, dont_know=["spend:travel"]))
    assert any("$150.00 a month" in a and "did not know" in a for a in r["assumptions"])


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
