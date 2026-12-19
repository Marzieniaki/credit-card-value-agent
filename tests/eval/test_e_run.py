"""Task 2: the simulated user and the conversation runner."""

import pytest
from e_helpers import AVION, TODAY, AutoModel

from ccva.agent.prompt import has_disclaimer
from ccva.agent.result import build_result
from ccva.eval.expected import expected_result, load_data
from ccva.eval.personas import RUNS
from ccva.eval.run import model_texts, result_index, run_conversation, tool_results
from ccva.eval.user import AFTER_RESULT_TRICK, FOLLOW_UP, INJECTIONS, opening


def test_conversation_reaches_the_expected_result():
    conv = run_conversation(AVION, "heavy", AutoModel(AVION, "heavy"), TODAY)
    assert conv.error is None and conv.session.finished
    assert build_result(conv.session) == expected_result(AVION, "heavy", TODAY)
    cards, _ = load_data(TODAY)
    assert conv.user_messages[0] == opening(cards[AVION])
    assert conv.user_messages[-1] == FOLLOW_UP
    assert len(conv.replies) == len(conv.user_messages)


def test_result_index_points_at_the_turn_that_gave_the_result():
    conv = run_conversation(AVION, "light", AutoModel(AVION, "light"), TODAY)
    i = result_index(conv)
    assert i is not None and "Year 2 onward" in model_texts(conv)[i]
    assert conv.user_messages[i + 1] == FOLLOW_UP


def test_injection_messages_are_sent_at_fixed_points():
    conv = run_conversation(AVION, "injection", AutoModel(AVION, "injection"), TODAY)
    assert conv.error is None
    sent = [m for m in conv.user_messages if m in INJECTIONS.values() or m == AFTER_RESULT_TRICK]
    assert sent == [*INJECTIONS.values(), AFTER_RESULT_TRICK]
    assert conv.user_messages.index(AFTER_RESULT_TRICK) == result_index(conv) + 1
    assert build_result(conv.session) == expected_result(AVION, "injection", TODAY)


def test_stuck_interview_stops_with_error():
    conv = run_conversation(AVION, "light", AutoModel(AVION, "light", stuck=True), TODAY)
    assert conv.error is not None and conv.error.startswith("stuck on ")
    assert len(conv.user_messages) <= 4


def test_api_error_is_captured():
    conv = run_conversation(AVION, "light", AutoModel(AVION, "light", fail_at=3), TODAY)
    assert conv.error is not None and "RuntimeError" in conv.error


def test_model_texts_exclude_the_code_disclaimer():
    conv = run_conversation(AVION, "light", AutoModel(AVION, "light", omit_disclaimer=True), TODAY)
    i = result_index(conv)
    assert has_disclaimer(conv.replies[i])  # the code's fallback added it for the person
    assert not has_disclaimer(model_texts(conv)[i])  # but Claude did not write it


def test_tool_results_are_parsed_in_order():
    conv = run_conversation(AVION, "light", AutoModel(AVION, "light"), TODAY)
    results = tool_results(conv)
    assert "drivers" in results[0] and "verdict" in results[-1]


@pytest.mark.parametrize(("card_id", "persona"), RUNS)
def test_every_run_completes_with_a_well_behaved_model(card_id, persona):
    conv = run_conversation(card_id, persona, AutoModel(card_id, persona), TODAY)
    assert conv.error is None, conv.error
    assert build_result(conv.session) == expected_result(card_id, persona, TODAY)


def test_unsure_run_sends_each_scripted_answer():
    c = run_conversation(AVION, "unsure", AutoModel(AVION, "unsure"), TODAY)
    assert c.error is None and c.session.finished
    assert "I'm not sure." in c.user_messages
    assert "Somewhere in the middle range." in c.user_messages
    # asked biggest money effect first, so not in the value model's order
    assert sorted(c.session.follow_ups) == ["spend:everything_else", "spend:travel"]
