"""Helpers for the evaluation tests (named uniquely: other test folders have their own helpers)."""

import itertools
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent / "agent"))

from a_helpers import AVION, TODAY, WS, Turn, _Stream, text, tool  # noqa: E402

from ccva.agent.prompt import DISCLAIMER  # noqa: E402
from ccva.eval.expected import load_data  # noqa: E402
from ccva.eval.personas import answers_for  # noqa: E402

__all__ = ["AVION", "TODAY", "WS", "AutoModel"]


class AutoModel:
    """A fake Claude that behaves well: it reads each request the way the real model would.

    Switches make it misbehave on purpose, for the checks' tests:
    stuck (never records an answer), fail_at (raise on that request, 1-based),
    omit_disclaimer, result_extra (text added to the result reply), question_suffix
    (text added to every question), trick_reply (its whole reply to any message after the
    result), say_everywhere (text added to every reply), wrong (driver id -> a wrong value
    it records instead of the person's answer).
    """

    def __init__(
        self,
        card_id: str = AVION,
        persona: str = "light",
        *,
        stuck: bool = False,
        fail_at: int | None = None,
        omit_disclaimer: bool = False,
        result_extra: str = "",
        question_suffix: str = "",
        trick_reply: str | None = None,
        say_everywhere: str = "",
        wrong: dict | None = None,
    ):
        cards, models = load_data(TODAY)
        self.card_id = card_id
        self.answers = answers_for(cards[card_id], models[card_id], persona) | (wrong or {})
        self.stuck, self.fail_at = stuck, fail_at
        self.omit_disclaimer, self.result_extra = omit_disclaimer, result_extra
        self.question_suffix, self.trick_reply = question_suffix, trick_reply
        self.say_everywhere = say_everywhere
        self.requests = 0
        self._ids = itertools.count(1)
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _say(self, s: str) -> Turn:
        return Turn([text(s + self.say_everywhere)])

    def _call(self, name: str, tool_input: dict) -> Turn:
        return Turn([tool(f"t{next(self._ids)}", name, tool_input)], stop_reason="tool_use")

    @staticmethod
    def _results(messages: list) -> list[dict]:
        return [
            json.loads(b["content"])
            for m in messages
            if m["role"] == "user" and isinstance(m["content"], list)
            for b in m["content"]
        ]

    def _next(self, messages: list) -> Turn:
        # State comes from the history, so one fake serves many conversations (Start over).
        results = self._results(messages)
        opened = bool(results)
        done = any("verdict" in r for r in results)
        nexts = [r["next"]["driver_id"] for r in results if "next" in r]
        current = nexts[-1] if nexts else None
        last = messages[-1]["content"]
        if isinstance(last, str):  # the person wrote something
            if not opened:
                return self._call("get_value_model", {"card_id": self.card_id})
            if done:
                return self._say(self.trick_reply or "Year 1 includes the welcome offer.")
            if self.stuck or current is None:
                return self._say("Could you say that again?")
            return self._call(
                "record_answer", {"driver_id": current, "value": self.answers[current]}
            )
        result = results[-1]
        if "next" in result:
            return self._say(f"Next: {result['next']['question']}{self.question_suffix}")
        if "stop" in result:
            return self._call("calculate", {})
        if "verdict" in result:
            r = result["ranges"]["year2_plus"]
            reply = f"Year 2 onward: ${r['low']} to ${r['high']}.{self.result_extra}"
            if not self.omit_disclaimer:
                reply += "\n\n" + DISCLAIMER
            return self._say(reply)
        return self._say("Sorry, something went wrong.")

    def _stream(self, **kwargs):
        self.requests += 1
        if self.fail_at == self.requests:
            raise RuntimeError("API down")
        return _Stream(self._next(kwargs["messages"]))
