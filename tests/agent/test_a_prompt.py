"""Piggy Bank: the agent's name, its fixed intro and the prompt rules that go with them."""

from ccva.agent import INTRO
from ccva.agent.prompt import AGENT_NAME, SYSTEM_PROMPT


def test_intro_is_the_fixed_text():
    assert INTRO == (
        "Hi, I'm Piggy Bank, a tool that checks whether one credit card is worth its fee for "
        "you. I'm not a general chat: I'll ask you a few quick questions, one for each thing "
        "about this card that changes the money, then show you the numbers."
    )


def test_prompt_has_the_follow_up_rule():
    assert (
        "- If record_answer returns follow_up, ask it once as one question: offer the three "
        'brackets by their labels, in order, plus "not sure". Then record "under", "between" '
        'or "over", a number if they give one, or "unknown".'
    ) in SYSTEM_PROMPT.replace("\\\n", "")


def test_prompt_gives_the_name():
    assert AGENT_NAME == "Piggy Bank"
    assert "Your name is Piggy Bank." in SYSTEM_PROMPT


def test_prompt_steers_off_topic_messages_back():
    assert "only here for the numbers" in SYSTEM_PROMPT
    assert "repeat the current question" in SYSTEM_PROMPT


def test_prompt_shows_the_summary_exactly():
    assert "summary" in SYSTEM_PROMPT
    assert "exactly as given" in SYSTEM_PROMPT
    for key in ("sum_text", "year1_note"):
        assert key in SYSTEM_PROMPT


def test_intro_is_not_in_the_prompt():
    # the page and the terminal show it; Claude never sees it as a message
    assert INTRO not in SYSTEM_PROMPT
