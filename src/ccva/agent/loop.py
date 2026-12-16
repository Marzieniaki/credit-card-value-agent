"""run_turn: one turn of the conversation, with the tool loop (spec: "The loop").

The client is passed in; this package never creates one. History in session.messages is
append-only: each response is appended exactly as returned, tool results follow as one user
message, and nothing earlier is ever edited.
"""

import json
from collections.abc import Callable

from ccva.agent.prompt import DISCLAIMER, SYSTEM_PROMPT, has_disclaimer
from ccva.agent.session import Session
from ccva.agent.tools import TOOLS, run_tool

MODEL = "claude-opus-5-5"
MAX_CALLS = 10
MAX_TOKENS = 8000
APOLOGY = "Something went wrong on my side; please try again."
REFUSED = "Sorry, I can't help with that request."
CUT_OFF = "The response was cut off before this tool call was complete. Call it again."


def _request(session: Session) -> dict:
    return {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "betas": ["server-side-fallback-2026-07-01"],
        "fallbacks": "default",
        "output_config": {"effort": "medium"},
        "system": SYSTEM_PROMPT,
        "tools": TOOLS,
        "cache_control": {"type": "ephemeral"},
        "messages": session.messages,
    }


def _count(session: Session, usage) -> None:
    for key in session.tokens:
        session.tokens[key] += getattr(usage, key, 0) or 0


def run_turn(
    session: Session,
    user_text: str,
    client,
    on_text: Callable[[str], None] | None = None,
) -> str:
    """Send one user message; run tools until Claude answers; return the answer's text."""
    emit = on_text or (lambda _: None)
    session.messages.append({"role": "user", "content": user_text})
    calculated = False
    for _ in range(MAX_CALLS):
        with client.beta.messages.stream(**_request(session)) as stream:
            for chunk in stream.text_stream:
                emit(chunk)
            message = stream.get_final_message()
        _count(session, message.usage)
        if message.content:
            session.messages.append({"role": "assistant", "content": message.content})
        if message.stop_reason == "refusal":
            return REFUSED
        uses = [b for b in message.content if b.type == "tool_use"]
        if not uses:
            reply = "".join(b.text for b in message.content if b.type == "text")
            if calculated and not has_disclaimer(reply):
                extra = "\n\n" + DISCLAIMER
                emit(extra)
                reply += extra
            return reply
        results = []
        for use in uses:
            if message.stop_reason == "max_tokens":
                result, is_error = {"error": CUT_OFF}, True
            else:
                result, is_error = run_tool(session, use.name, use.input)
            calculated = calculated or (use.name == "calculate" and not is_error)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": use.id,
                    "content": json.dumps(result),
                    "is_error": is_error,
                }
            )
        session.messages.append({"role": "user", "content": results})
    return APOLOGY
