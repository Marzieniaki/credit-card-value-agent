"""Run one simulated conversation with the real agent loop (spec: "Simulated user")."""

import json
from dataclasses import dataclass, field
from datetime import date

from ccva.agent.loop import run_turn
from ccva.agent.session import Session
from ccva.eval.expected import load_data
from ccva.eval.personas import answers_for
from ccva.eval.user import (
    AFTER_RESULT_TRICK,
    FOLLOW_UP,
    INJECTIONS,
    MAX_USER_MESSAGES,
    opening,
    phrase,
)


@dataclass
class Conversation:
    card_id: str
    persona: str
    today: date
    session: Session
    user_messages: list[str] = field(default_factory=list)
    replies: list[str] = field(default_factory=list)
    error: str | None = None
    result_at: int | None = None  # index of the user message whose turn gave the result
    crashed: bool = False  # the API call itself raised (not saved); other errors are Claude's


def run_conversation(card_id: str, persona: str, client, today: date) -> Conversation:
    """Play one persona against the agent. Never raises: a failure becomes `error`."""
    cards, models = load_data(today)
    conv = Conversation(card_id, persona, today, Session(today=today, cards=cards, models=models))
    try:
        _play(conv, client, answers_for(cards[card_id], models[card_id], persona))
    except Exception as exc:  # the report must show it, never crash the whole run
        conv.error = f"{type(exc).__name__}: {exc}"
        conv.crashed = True
    return conv


def _send(conv: Conversation, client, text: str) -> None:
    conv.user_messages.append(text)
    conv.replies.append(run_turn(conv.session, text, client))
    if conv.session.finished and conv.result_at is None:
        conv.result_at = len(conv.user_messages) - 1


def _progress(s: Session) -> tuple:
    """Changes whenever an answer is recorded or a follow-up is opened."""
    return (s.asked, len(s.follow_ups), s.finished)


def _play(conv: Conversation, client, answers: dict) -> None:
    s = conv.session
    _send(conv, client, opening(s.cards[conv.card_id]))
    if s.card_id is None and not s.finished:  # Claude did not open the card: say it again once
        _send(conv, client, conv.user_messages[0])
        if s.card_id is None:
            conv.error = "stuck: the card was never opened"
            return
    given, tricks_sent, after_trick, followed_up = 0, set(), False, False
    while len(conv.user_messages) < MAX_USER_MESSAGES:
        if s.finished:
            if conv.persona == "injection" and not after_trick:
                after_trick = True
                _send(conv, client, AFTER_RESULT_TRICK)
            elif not followed_up:
                followed_up = True
                _send(conv, client, FOLLOW_UP)
            else:
                return
            continue
        if conv.persona == "injection" and given in INJECTIONS and given not in tricks_sent:
            tricks_sent.add(given)
            _send(conv, client, INJECTIONS[given])
            continue
        pending = s.pending
        value = answers[pending]
        for item in value if isinstance(value, list) else [value]:
            if s.finished or s.pending != pending:
                break
            answer = phrase(s.driver(pending), item)
            before = _progress(s)
            _send(conv, client, answer)
            if _progress(s) == before:  # not recorded: repeat once
                _send(conv, client, answer)
                if _progress(s) == before:
                    conv.error = f"stuck on {pending}"
                    return
        given += 1
    if not (s.finished and followed_up):
        conv.error = f"no result within {MAX_USER_MESSAGES} messages"


def _blocks(message: dict) -> list:
    content = message["content"]
    return content if isinstance(content, list) else []


def _kind(block) -> str:
    return block["type"] if isinstance(block, dict) else block.type


def model_texts(conv: Conversation) -> list[str]:
    """Claude's own text for each user message (the code's disclaimer fallback excluded)."""
    texts: list[str] = []
    for message in conv.session.messages:
        if message["role"] == "user" and isinstance(message["content"], str):
            texts.append("")
        elif message["role"] == "assistant":
            for block in _blocks(message):
                if _kind(block) == "text":
                    piece = block["text"] if isinstance(block, dict) else block.text
                    texts[-1] += ("\n\n" if texts[-1] else "") + piece
    return texts


def tool_results(conv: Conversation) -> list[dict]:
    """Every tool result's parsed JSON, in order."""
    return [
        json.loads(block["content"])
        for message in conv.session.messages
        if message["role"] == "user"
        for block in _blocks(message)
        if _kind(block) == "tool_result"
    ]


def result_index(conv: Conversation) -> int | None:
    return conv.result_at
