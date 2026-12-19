"""Phase 5 Task 5: the terminal chat script, run offline with a fake client."""

import importlib.util
from pathlib import Path

from a_helpers import AVION, TODAY, FakeClient, Turn, text

SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "chat.py"


def _load():
    spec = importlib.util.spec_from_file_location("chat", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Terminal:
    def __init__(self, lines):
        self.lines = list(lines)
        self.out: list[str] = []

    def input(self, prompt=""):
        if not self.lines:
            raise EOFError
        return self.lines.pop(0)

    def print(self, *parts, end="\n", flush=False):
        self.out.append(" ".join(str(p) for p in parts) + end)

    @property
    def text(self):
        return "".join(self.out)


def _run(lines, turns, argv=()):
    term = Terminal(lines)
    client = FakeClient(turns)
    code = _load().main(
        list(argv),
        client_factory=lambda: client,
        input_fn=term.input,
        print_fn=term.print,
        today=TODAY,
    )
    return code, term, client


def test_no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    term = Terminal([])
    assert _load().main([], input_fn=term.input, print_fn=term.print, today=TODAY) == 1
    assert "ANTHROPIC_API_KEY is not set" in term.text


def test_chat_and_quit():
    code, term, client = _run(["hello", "quit"], [Turn([text("Hi there!")])])
    assert code == 0
    assert "costs a little per message" in term.text
    assert "Hi there!" in term.text
    assert "Tokens used: 100 input, 20 output" in term.text
    assert len(client.requests) == 1


def test_chat_shows_the_intro_and_the_name():
    from ccva.agent import INTRO

    code, term, client = _run(["hello", "quit"], [Turn([text("Hi there!")])])
    assert code == 0
    assert term.text.index(INTRO) < term.text.index("Hi there!")
    assert "Piggy Bank: Hi there!" in term.text
    # the intro is shown, never sent to Claude
    assert INTRO not in str(client.requests)


def test_end_of_input_quits():
    code, term, _ = _run([], [])
    assert code == 0 and "Tokens used" in term.text


def test_blank_lines_ignored():
    code, _, client = _run(["", "   ", "quit"], [])
    assert code == 0 and client.requests == []


def test_restart_starts_a_fresh_session():
    code, _, client = _run(
        ["hello", "restart", "again", "quit"], [Turn([text("one")]), Turn([text("two")])]
    )
    assert code == 0
    assert client.requests[0]["messages"] == [{"role": "user", "content": "hello"}]
    assert client.requests[1]["messages"] == [{"role": "user", "content": "again"}]


def test_card_opening_line():
    code, term, client = _run(["quit"], [Turn([text("Let's start.")])], ["--card", AVION])
    assert code == 0
    assert client.requests[0]["messages"][0]["content"] == (
        "I'd like to check whether the RBC Avion Visa Infinite is worth it for me."
    )
    assert "Let's start." in term.text


def test_restart_with_card_opens_it_again():
    code, _, client = _run(
        ["restart", "quit"], [Turn([text("a")]), Turn([text("b")])], ["--card", AVION]
    )
    assert len(client.requests) == 2
    assert client.requests[1]["messages"][0]["content"].startswith("I'd like to check whether")


def test_unknown_card():
    code, term, client = _run([], [], ["--card", "nope"])
    assert code == 1 and "nope" in term.text and client.requests == []


def test_api_failure_is_reported_not_raised():
    code, term, _ = _run(["hello", "quit"], [])  # the fake client has no turn to give
    assert code == 0 and "failed" in term.text


def test_card_is_opened_in_the_session():
    from a_helpers import tool

    turns = [
        Turn(
            [tool("x", "record_answer", {"driver_id": "carried_balance", "value": 0})], "tool_use"
        ),
        Turn([text("Next question.")]),
    ]
    code, _, client = _run(["quit"], turns, ["--card", AVION])
    results = client.requests[1]["messages"][-1]["content"]
    assert results[0]["is_error"] is False, results[0]["content"]  # the card was already open


def test_stale_card_refused():
    from datetime import date

    term = Terminal([])
    code = _load().main(
        ["--card", AVION],
        client_factory=lambda: FakeClient([]),
        input_fn=term.input,
        print_fn=term.print,
        today=date(2027, 7, 1),
    )
    assert code == 1 and "2026-12-11" in term.text


class _Interrupting(FakeClient):
    def _stream(self, **kwargs):
        raise KeyboardInterrupt


def test_ctrl_c_during_reply_stops_the_reply_not_the_chat():
    # review #3
    term = Terminal(["hello", "quit"])
    code = _load().main(
        [],
        client_factory=lambda: _Interrupting([]),
        input_fn=term.input,
        print_fn=term.print,
        today=TODAY,
    )
    assert code == 0 and "Stopped" in term.text and "Tokens used" in term.text


def test_cache_writes_counted():
    # review #7
    usage = {
        "input_tokens": 100,
        "output_tokens": 20,
        "cache_creation_input_tokens": 3000,
        "cache_read_input_tokens": 0,
    }
    code, term, _ = _run(["hello", "quit"], [Turn([text("hi")], usage=usage)])
    assert "3000 written to cache" in term.text
