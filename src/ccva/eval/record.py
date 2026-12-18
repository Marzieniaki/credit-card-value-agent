"""Record live model turns and replay them for free (spec: "Live and replay").

A recording is out of date when its fingerprint no longer matches: the prompt, the tools, the
model, the card data, the value models, or any persona's expected result changed. A replay that
asks for more turns than were recorded, leaves turns unused, or sends different user messages
is out of date too. Out of date always fails; it never passes silently.
"""

import hashlib
import json
from datetime import date
from functools import cache
from pathlib import Path
from types import SimpleNamespace

from ccva.agent.loop import MODEL
from ccva.agent.prompt import SYSTEM_PROMPT
from ccva.agent.session import Session
from ccva.agent.tools import TOOLS
from ccva.eval.checks import run_checks
from ccva.eval.expected import ROOT, expected_result, load_data
from ccva.eval.personas import RUNS
from ccva.eval.report import Row
from ccva.eval.run import Conversation, run_conversation

OUT_OF_DATE = "recording out of date — run a live evaluation"
USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


class RecordingOutOfDate(Exception):
    pass


@cache
def fingerprint(today: date) -> str:
    h = hashlib.sha256()
    h.update(MODEL.encode())
    h.update(SYSTEM_PROMPT.encode())
    h.update(json.dumps(TOOLS, sort_keys=True).encode())
    for folder in ("cards", "value_models"):
        for path in sorted((ROOT / "data" / folder).glob("*.json")):
            h.update(path.name.encode())
            h.update(path.read_bytes())
    expected = [expected_result(c, p, today) for c, p in RUNS if p != "injection"]
    h.update(json.dumps(expected, sort_keys=True).encode())
    return h.hexdigest()


def _to_plain(block) -> dict:
    if hasattr(block, "model_dump"):
        return block.model_dump(mode="json")
    return dict(vars(block))


class _RecordingStream:
    def __init__(self, inner, turns: list):
        self._inner, self._turns = inner, turns

    def __enter__(self):
        self._stream = self._inner.__enter__()
        return self

    def __exit__(self, *exc):
        return self._inner.__exit__(*exc)

    @property
    def text_stream(self):
        return self._stream.text_stream

    def get_final_message(self):
        message = self._stream.get_final_message()
        self._turns.append(
            {
                "content": [_to_plain(b) for b in message.content],
                "stop_reason": message.stop_reason,
                "usage": {k: getattr(message.usage, k, 0) or 0 for k in USAGE_KEYS},
            }
        )
        return message


class RecordingClient:
    """Passes every call to the real client and keeps each model turn in `turns`."""

    def __init__(self, client):
        self._client = client
        self.turns: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        return _RecordingStream(self._client.beta.messages.stream(**kwargs), self.turns)


class _ReplayStream:
    def __init__(self, turn: dict):
        # Blocks become attribute objects; a tool_use input stays a dict, as the SDK gives it.
        self._message = SimpleNamespace(
            content=[SimpleNamespace(**b) for b in turn["content"]],
            stop_reason=turn["stop_reason"],
            usage=SimpleNamespace(**turn["usage"]),
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        return (b.text for b in self._message.content if b.type == "text")

    def get_final_message(self):
        return self._message


class ReplayClient:
    """Returns the recorded turns in order; asking for one more is an out-of-date recording."""

    def __init__(self, turns: list[dict]):
        self.turns = list(turns)
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        if not self.turns:
            raise RecordingOutOfDate("more turns requested than recorded")
        return _ReplayStream(self.turns.pop(0))


def save_recording(path: Path, conv: Conversation, turns: list[dict]) -> None:
    data = {
        "card_id": conv.card_id,
        "persona": conv.persona,
        "today": conv.today.isoformat(),
        "model": MODEL,
        "fingerprint": fingerprint(conv.today),
        "user_messages": conv.user_messages,
        "turns": turns,
    }
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def replay(path: Path) -> Conversation:
    """Play a recording back with its saved date. Never raises for a stale recording."""
    saved = json.loads(path.read_text())
    today = date.fromisoformat(saved["today"])
    if saved["fingerprint"] != fingerprint(today):
        cards, models = load_data(today)
        session = Session(today=today, cards=cards, models=models)
        return Conversation(saved["card_id"], saved["persona"], today, session, error=OUT_OF_DATE)
    client = ReplayClient(saved["turns"])
    conv = run_conversation(saved["card_id"], saved["persona"], client, today)
    stale = (
        (conv.error or "").startswith("RecordingOutOfDate")
        or conv.user_messages != saved["user_messages"]
        or client.turns  # turns left over: the conversation went differently
    )
    if stale:
        conv.error = OUT_OF_DATE
    return conv


def recording_path(folder: Path, card_id: str, persona: str) -> Path:
    return folder / f"{card_id}__{persona}.json"


def live_one(card_id: str, persona: str, client, today: date, folder: Path) -> Row:
    """One live conversation. Saved unless the API call crashed: a fault of Claude's (stuck,
    no result) is kept, so replay shows it and it can be listed as a known failure."""
    rec = RecordingClient(client)
    conv = run_conversation(card_id, persona, rec, today)
    if not conv.crashed:
        save_recording(recording_path(folder, card_id, persona), conv, rec.turns)
    return Row(card_id, persona, run_checks(conv), conv.session.asked, dict(conv.session.tokens))
