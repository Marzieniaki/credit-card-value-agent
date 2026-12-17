"""Phase 5 Task 3: the four tools, their schemas, input checks and dispatch."""

import pytest
from a_helpers import AVION, session_for

from ccva.agent.tools import TOOLS, run_tool

NAMES = ["lookup_card", "get_value_model", "record_answer", "calculate"]


def test_tools_list_names():
    assert [t["name"] for t in TOOLS] == NAMES
    for t in TOOLS:
        assert t["description"]
        assert t["input_schema"]["type"] == "object"
        assert t["input_schema"]["additionalProperties"] is False
        assert t["eager_input_streaming"] is True


def test_record_answer_schema_accepts_every_value_form():
    schema = next(t for t in TOOLS if t["name"] == "record_answer")["input_schema"]
    kinds = {option["type"] for option in schema["properties"]["value"]["anyOf"]}
    assert kinds == {"boolean", "integer", "number", "string"}


def test_lookup_exact_id():
    out, err = run_tool(session_for(), "lookup_card", {"query": AVION})
    assert not err and out["found"]["id"] == AVION
    assert out["found"]["last_verified"] == "2026-12-11"
    assert out["found"]["freshness"] == "current"
    assert out["found"]["sources"]


def test_lookup_by_name_word():
    out, err = run_tool(session_for(), "lookup_card", {"query": "AVION"})
    assert not err and out["found"]["id"] == AVION


def test_lookup_ambiguous():
    out, err = run_tool(session_for(), "lookup_card", {"query": "rbc"})
    assert not err and "found" not in out
    assert len(out["matches"]) == 3
    assert all(set(m) == {"id", "name"} for m in out["matches"])


def test_lookup_close_match_with_typo():
    out, _ = run_tool(session_for(), "lookup_card", {"query": "aventra"})
    assert [m["id"] for m in out["matches"]] == ["cibc_aventura_visa_infinite"]


def test_lookup_none():
    out, err = run_tool(session_for(), "lookup_card", {"query": "zzz"})
    assert not err and out == {"matches": []}


@pytest.mark.parametrize("query", ["", "   ", "x" * 500])
def test_lookup_bad_query(query):
    out, err = run_tool(session_for(), "lookup_card", {"query": query})
    assert err and "query" in out["error"]


def test_unknown_tool():
    out, err = run_tool(session_for(), "delete_card", {})
    assert err and "delete_card" in out["error"]


def test_extra_field_rejected():
    s = session_for(AVION)
    out, err = run_tool(s, "record_answer", {"driver_id": "carried_balance", "value": 0, "x": 1})
    assert err and s.asked == 0


def test_missing_field_rejected():
    out, err = run_tool(session_for(AVION), "record_answer", {"driver_id": "carried_balance"})
    assert err and "value" in out["error"]


def test_input_not_a_dict():
    out, err = run_tool(session_for(AVION), "record_answer", "carried_balance=0")
    assert err


def test_record_answer_string_number():
    out, err = run_tool(
        session_for(AVION), "record_answer", {"driver_id": "carried_balance", "value": "500"}
    )
    assert err and "a number" in out["error"]


def test_rule_error_becomes_error_result():
    out, err = run_tool(
        session_for(AVION), "record_answer", {"driver_id": "spend:travel", "value": 1}
    )
    assert err and "carried_balance" in out["error"]


def test_calculate_before_finished():
    out, err = run_tool(session_for(AVION), "calculate", {})
    assert err and "not finished" in out["error"]


def test_dispatch_end_to_end():
    s = session_for()
    out, err = run_tool(s, "get_value_model", {"card_id": AVION})
    assert not err
    out, err = run_tool(s, "record_answer", {"driver_id": "carried_balance", "value": 0})
    while "next" in out:
        assert not err
        d = out["next"]["driver_id"]
        unit = next(x for x in s.model.drivers if x.id == d).plausible_range.unit
        value = {"chance": False, "cents_per_point": "mid", "cards": 0}.get(unit, 100)
        out, err = run_tool(s, "record_answer", {"driver_id": d, "value": value})
    assert "stop" in out
    out, err = run_tool(s, "calculate", {})
    assert not err and set(out["ranges"]) == {"year1", "year2_plus"}


def test_unexpected_tool_failure_becomes_error_result(monkeypatch):
    # review #2: any exception must still give a result, or the history loses a tool_result
    s = session_for()

    def broken(card_id):
        raise ZeroDivisionError("boom")

    monkeypatch.setattr(s, "open_card", broken)
    out, err = run_tool(s, "get_value_model", {"card_id": AVION})
    assert err and "ZeroDivisionError" in out["error"]


def test_second_card_message_does_not_promise_restart():
    # review #4: restart in the chat reopens the same --card, so do not promise another card
    out, err = run_tool(
        session_for(AVION), "get_value_model", {"card_id": "rbc_cash_back_mastercard"}
    )
    assert err and "restart" not in out["error"]
