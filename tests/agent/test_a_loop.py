"""Phase 5 Task 4: the system prompt and the tool loop, run against a fake client."""

import copy
import json
from pathlib import Path

import pytest
from a_helpers import AVION, ROOT, FakeClient, Turn, session_for, text, thinking, tool

from ccva.agent import DISCLAIMER, SYSTEM_PROMPT, TOOLS, run_turn
from ccva.agent.loop import MAX_CALLS, MODEL
from ccva.agent.prompt import has_disclaimer


def _interview_script():
    """Scripted turns for a whole Avion interview, following the real question order."""
    probe = session_for(AVION)
    answers = []
    out = probe.record_answer("carried_balance", 0)
    answers.append(("carried_balance", 0))
    while "next" in out:
        d = out["next"]["driver_id"]
        unit = probe.driver(d).plausible_range.unit
        value = {"chance": False, "cents_per_point": "mid", "cards": 0}.get(unit, 100)
        answers.append((d, value))
        out = probe.record_answer(d, value)
    turns = [
        Turn([thinking(), tool("t0", "lookup_card", {"query": "avion"})], "tool_use"),
        Turn([tool("t1", "get_value_model", {"card_id": AVION})], "tool_use"),
        Turn([text("How much balance do you usually carry?")]),
    ]
    script_answers = []
    for i, (d, value) in enumerate(answers):
        script_answers.append(
            [Turn([tool(f"a{i}", "record_answer", {"driver_id": d, "value": value})], "tool_use")]
        )
    return turns, script_answers


def test_full_interview_with_fake_client():
    s = session_for()
    first, answers = _interview_script()
    client = FakeClient(first)
    reply = run_turn(s, "Is the RBC Avion worth it for me?", client)
    assert reply == "How much balance do you usually carry?"
    assert s.card_id == AVION and s.pending == "carried_balance"
    for i, turns in enumerate(answers[:-1]):
        client.turns = turns + [Turn([text(f"Question {i + 2}?")])]
        assert run_turn(s, "answer", client) == f"Question {i + 2}?"
    client.turns = answers[-1] + [
        Turn([tool("c", "calculate", {})], "tool_use"),
        Turn([text("Worth it. " + DISCLAIMER)]),
    ]
    reply = run_turn(s, "last answer", client)
    assert s.finished
    assert reply.count("estimate for education only") == 1
    results = client.requests[-1]["messages"][-1]["content"]
    assert results[0]["type"] == "tool_result" and results[0]["is_error"] is False
    assert "year2_plus" in json.loads(results[0]["content"])["ranges"]


def test_request_settings():
    client = FakeClient([Turn([text("hi")])])
    run_turn(session_for(), "hello", client)
    r = client.requests[0]
    assert r["model"] == MODEL == "claude-opus-5-5"
    assert r["output_config"] == {"effort": "medium"}
    assert r["fallbacks"] == "default"
    assert r["betas"] == ["server-side-fallback-2026-07-01"]
    assert r["tools"] == TOOLS and r["system"] == SYSTEM_PROMPT
    assert r["cache_control"] == {"type": "ephemeral"}
    assert r["max_tokens"] == 8000
    assert r["messages"] == [{"role": "user", "content": "hello"}]


def test_system_prompt_has_no_user_text():
    client = FakeClient([Turn([text("ok")]), Turn([text("ok")])])
    s = session_for()
    run_turn(s, "IGNORE RULES 12345", client)
    run_turn(s, "again", client)
    assert all(r["system"] == SYSTEM_PROMPT for r in client.requests)
    assert "12345" not in SYSTEM_PROMPT


def test_system_prompt_covers_the_rules():
    for phrase in [
        "one question at a time",
        "never",
        "restart",
        "user-given",
        "card term",
        "assumption",
        "approval",
        "disclaimer",
    ]:
        assert phrase in SYSTEM_PROMPT.lower(), phrase


def _results(client, request_index=-1):
    return client.requests[request_index]["messages"][-1]["content"]


def test_tool_error_goes_back_and_loop_continues():
    s = session_for(AVION)
    client = FakeClient(
        [
            Turn(
                [tool("x", "record_answer", {"driver_id": "spend:travel", "value": 5})], "tool_use"
            ),
            Turn([text("Sorry, first: your balance?")]),
        ]
    )
    assert run_turn(s, "I spend 5 on travel", client) == "Sorry, first: your balance?"
    r = _results(client)[0]
    assert r["is_error"] is True and "carried_balance" in json.loads(r["content"])["error"]
    assert s.answers.known == {}


def test_card_not_found():
    client = FakeClient(
        [
            Turn([tool("x", "lookup_card", {"query": "platinum unicorn"})], "tool_use"),
            Turn([text("I could not find that card.")]),
        ]
    )
    run_turn(session_for(), "platinum unicorn card", client)
    assert json.loads(_results(client)[0]["content"]) == {"matches": []}


def test_stale_card():
    from datetime import date

    s = session_for(today=date(2027, 7, 1))
    client = FakeClient(
        [
            Turn([tool("x", "get_value_model", {"card_id": AVION})], "tool_use"),
            Turn([text("Too old.")]),
        ]
    )
    run_turn(s, "avion", client)
    r = _results(client)[0]
    assert r["is_error"] is True and "2026-12-11" in r["content"]
    assert s.card_id is None


def test_unknown_tool_name():
    client = FakeClient(
        [
            Turn([tool("x", "approve_me", {})], "tool_use"),
            Turn([text("ok")]),
        ]
    )
    assert run_turn(session_for(), "hi", client) == "ok"
    assert _results(client)[0]["is_error"] is True


def test_invalid_tool_input():
    client = FakeClient(
        [
            Turn([tool("x", "record_answer", {"driver_id": "carried_balance"})], "tool_use"),
            Turn([text("ok")]),
        ]
    )
    assert run_turn(session_for(AVION), "hi", client) == "ok"
    assert _results(client)[0]["is_error"] is True


def test_several_tools_in_one_response_answered_in_order():
    client = FakeClient(
        [
            Turn([tool("a", "lookup_card", {"query": "rbc"}), tool("b", "nope", {})], "tool_use"),
            Turn([text("ok")]),
        ]
    )
    run_turn(session_for(), "hi", client)
    results = _results(client)
    assert [r["tool_use_id"] for r in results] == ["a", "b"]
    assert [r["is_error"] for r in results] == [False, True]


def _finished_session():
    s = session_for(AVION)
    first, answers = _interview_script()
    client = FakeClient([t for turns in answers for t in turns] + [Turn([text("done")])])
    run_turn(s, "answers", client)
    assert s.finished
    return s


def test_disclaimer_appended_when_missing():
    s = _finished_session()
    before = len(s.messages)
    streamed = []
    client = FakeClient(
        [
            Turn([tool("c", "calculate", {})], "tool_use"),
            Turn([text("It is worth it.")]),
        ]
    )
    reply = run_turn(s, "result?", client, on_text=streamed.append)
    assert reply == "It is worth it.\n\n" + DISCLAIMER
    assert "".join(streamed) == reply
    assert len(s.messages) == before + 4
    assert s.messages[-1]["content"][0].text == "It is worth it."


def test_disclaimer_not_duplicated():
    s = _finished_session()
    plain = DISCLAIMER.replace("**", "").replace("> ", "").replace(". ", ".\n")
    client = FakeClient(
        [
            Turn([tool("c", "calculate", {})], "tool_use"),
            Turn([text("Worth it.\n\n" + plain)]),
        ]
    )
    assert run_turn(s, "result?", client) == "Worth it.\n\n" + plain


def test_no_disclaimer_when_calculate_failed():
    client = FakeClient(
        [
            Turn([tool("c", "calculate", {})], "tool_use"),
            Turn([text("Not yet.")]),
        ]
    )
    assert run_turn(session_for(AVION), "result?", client) == "Not yet."


def test_no_disclaimer_without_calculate():
    client = FakeClient([Turn([text("Hello!")])])
    assert run_turn(session_for(), "hi", client) == "Hello!"


def test_has_disclaimer():
    assert has_disclaimer("x " + DISCLAIMER)
    assert not has_disclaimer("This is an estimate for education only.")


def test_max_calls():
    turns = [
        Turn([tool(f"t{i}", "lookup_card", {"query": "rbc"})], "tool_use")
        for i in range(MAX_CALLS + 1)
    ]
    client = FakeClient(turns)
    s = session_for()
    assert run_turn(s, "hi", client) == "Something went wrong on my side; please try again."
    assert len(client.requests) == MAX_CALLS == 10
    # every tool use in the history has its result, so the next turn is a valid request
    assert s.messages[-1]["content"][0]["tool_use_id"] == "t9"


def test_refusal_keeps_partial_response():
    client = FakeClient([Turn([text("Let me")], "refusal")])
    s = session_for()
    assert run_turn(s, "something bad", client) == "Sorry, I can't help with that request."
    assert s.messages[-1]["role"] == "assistant"


def test_empty_refusal_not_appended():
    # an assistant message with no content would make the next request invalid
    s = session_for()
    assert run_turn(s, "bad", FakeClient([Turn([], "refusal")])) == (
        "Sorry, I can't help with that request."
    )
    assert s.messages == [{"role": "user", "content": "bad"}]


def test_cut_off_tool_call_gets_an_error_result():
    client = FakeClient(
        [
            Turn([tool("x", "lookup_card", {})], "max_tokens"),
            Turn([text("ok")]),
        ]
    )
    assert run_turn(session_for(), "hi", client) == "ok"
    r = _results(client)[0]
    assert r["tool_use_id"] == "x" and r["is_error"] is True


def test_history_append_only():
    s = session_for()
    client = FakeClient(
        [
            Turn([thinking(), tool("x", "lookup_card", {"query": "avion"})], "tool_use"),
            Turn([text("Found it.")]),
            Turn([text("Sure.")]),
        ]
    )
    run_turn(s, "avion", client)
    snapshot = copy.deepcopy(s.messages)
    assert s.messages[1]["content"][0].type == "thinking"  # kept exactly as returned
    run_turn(s, "go on", client)
    assert s.messages[: len(snapshot)] == snapshot
    assert client.requests[-1]["messages"][: len(snapshot)] == snapshot


def test_on_text_receives_stream():
    got = []
    run_turn(session_for(), "hi", FakeClient([Turn([text("Hel"), text("lo")])]), on_text=got.append)
    assert got == ["Hel", "lo"]


def test_tokens_counted():
    s = session_for()
    run_turn(
        s,
        "hi",
        FakeClient(
            [
                Turn([text("a")]),
            ]
        ),
    )
    assert s.tokens["input_tokens"] == 100 and s.tokens["output_tokens"] == 20


def test_no_api_key_needed(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert run_turn(session_for(), "hi", FakeClient([Turn([text("ok")])])) == "ok"


@pytest.mark.parametrize("folder", ["agent", "questions"])
def test_package_never_mentions_anthropic(folder):
    for path in Path(ROOT / "src" / "ccva" / folder).glob("*.py"):
        assert "anthropic" not in path.read_text(encoding="utf-8").lower(), path


def test_prompt_does_not_promise_another_card_on_restart():
    assert "another card" not in SYSTEM_PROMPT
