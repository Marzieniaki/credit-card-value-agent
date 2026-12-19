"""The FastAPI app: five endpoints over the Phase 5 agent, plus the static page.

Run locally:  uv run --env-file .env fastapi dev
"""

import asyncio
import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import httpx
from anthropic import APIError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.sse import EventSourceResponse, format_sse_event
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ccva.agent import DISCLAIMER, INTRO, AgentError, Session, run_turn
from ccva.agent.result import build_result
from ccva.agent.session import card_summary
from ccva.cards import freshness, load_all_cards
from ccva.value_model import load_all_value_models
from ccva.web.requests import (
    BANKS,
    GITHUB_ERRORS,
    REQUEST_MESSAGES,
    CardRequestBody,
    CardRequestError,
    GitHubIssues,
    default_github_factory,
    file_request,
    parse_card_request,
)
from ccva.web.settings import Settings, toronto_today
from ccva.web.store import (
    Conversation,
    DailyCounter,
    DailySpend,
    Store,
    VisitorCounter,
    cost_usd,
    log_end,
)
from ccva.web.visitor import visitor_key

log = logging.getLogger("ccva.web")


def _setup_logging() -> None:
    """Print ccva.web INFO lines (one per finished conversation) on the server's output.

    The server only sets up its own loggers, so without this the lines are dropped.
    """
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        log.addHandler(handler)
    log.setLevel(logging.INFO)


ROOT = Path(__file__).resolve().parents[3]
STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 4096
GITHUB_SLOTS = 4  # card-request calls to GitHub running at once

BASELINE = "These figures compare having this card with not having it."
TABLE_NOTE = (
    "This table uses your answers plus the assumptions listed below; perks you weren't asked "
    "about count as not used. The range at the top also allows for what we don't know, so its "
    "most likely figure can differ from this total."
)
DISCLAIMER_TEXT = re.sub(r"\s+", " ", DISCLAIMER.replace("**", "").replace(">", " ")).strip()

MESSAGES = {
    "limit": "The demo has reached today's limit. Please try again tomorrow.",
    "visitor": "You've reached today's limit of {n} checks. Please try again tomorrow.",
    "message_limit": (
        "This conversation has reached its message limit. Choose Start over to run a new check."
    ),
    "too_fast": "Please wait a moment before sending another message.",
    "too_long": "Please keep messages under {n} characters.",
    "expired": "This conversation has expired. Choose Start over to begin again.",
    "api_failed": "Something went wrong on our side. Please try sending your message again.",
    "no_key": "The demo is not available right now.",
    "unknown_card": "That card is not in our list.",
    "stale": "This card's terms are too old to give a verdict.",
    "busy": "The agent is still replying. Please wait for the reply to finish.",
    "not_ready": "The result is not ready yet. Please answer the agent's questions first.",
    "invalid": "Please check your input and try again.",
}

CSP = (
    "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; "
    "img-src 'self'; frame-ancestors 'none'"
)


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(max_length=2000)]


def _event(event: str, data: dict) -> str:
    out = format_sse_event(data_str=json.dumps(data), event=event)
    return out.decode() if isinstance(out, bytes) else out


def default_client_factory() -> Any:
    import anthropic

    return anthropic.Anthropic()


def _error(status: int, key: str, **fmt) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": MESSAGES[key].format(**fmt)})


def _request_error(status: int, key: str, **fmt) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": REQUEST_MESSAGES[key].format(**fmt)})


def create_app(
    settings: Settings,
    client_factory: Callable[[], Any],
    today_fn: Callable[[], date] = toronto_today,
    now_fn: Callable[[], float] = time.monotonic,
    github_factory: Callable[[Settings], GitHubIssues] = default_github_factory,
) -> FastAPI:
    _setup_logging()
    app = FastAPI(title="Credit Card Value Agent", max_body_size=MAX_BODY_BYTES)
    cards = load_all_cards(ROOT / "data" / "cards", today=today_fn())
    models = load_all_value_models(ROOT / "data" / "value_models", cards)

    store = Store(settings.conversation_idle_minutes)
    app.state.settings = settings
    app.state.store = store
    app.state.daily = DailyCounter(settings.daily_conversation_limit)
    app.state.visitors = VisitorCounter(settings.conversations_per_visitor)
    app.state.spend = DailySpend(settings.daily_spend_limit_usd)
    app.state.client = None
    app.state.request_daily = DailyCounter(settings.card_requests_per_day)
    app.state.request_visitors = VisitorCounter(settings.card_requests_per_visitor)
    app.state.github = None
    # Checking room and counting a start happen together, so starts sent at once can't all pass.
    start_lock = threading.Lock()
    # Card requests reserve their place in both counters under a short lock (so the limits hold
    # for requests sent at once), call GitHub outside it, and give the place back if GitHub
    # fails. At most GITHUB_SLOTS calls run at once; a request that finds them all busy gets
    # "not available" straight away, so a slow GitHub can't take every server worker and stall
    # the card check.
    request_lock = threading.Lock()
    github_slots = threading.BoundedSemaphore(GITHUB_SLOTS)

    def client() -> Any:
        if app.state.client is None:
            app.state.client = client_factory()
        return app.state.client

    app.state.get_client = client

    def github() -> GitHubIssues:
        if app.state.github is None:
            app.state.github = github_factory(settings)
        return app.state.github

    def _visitor(request: Request) -> str:
        return visitor_key(
            request.client.host if request.client else None,
            # every header line, in order: a forged line of the visitor's comes first
            ",".join(request.headers.getlist("x-forwarded-for")),
            settings.trusted_proxy_hops,
        )

    def sweep() -> None:
        for conv in store.sweep(now_fn()):
            log_end(conv, "expired")

    def conversation(sid: str) -> Conversation | None:
        sweep()
        return store.get(sid, now_fn())

    app.state.conversation = conversation

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(RequestValidationError)
    async def plain_validation_error(request: Request, exc: RequestValidationError):
        return _error(422, "invalid")

    @app.get("/api/cards")
    def list_cards() -> list[dict]:
        today = today_fn()
        return [card_summary(card, today) for card in cards.values()]

    @app.get("/api/banks")
    def list_banks() -> list[str]:
        return list(BANKS)

    @app.post("/api/card-requests", status_code=201)
    def request_card(body: CardRequestBody, request: Request):
        try:
            req = parse_card_request(body)
        except CardRequestError as exc:
            return _request_error(422, exc.key)
        # Before the limits, so a switched-off feature uses none of the visitor's requests.
        if not settings.card_requests_ready:
            return _request_error(503, "unavailable")
        today, visitor = today_fn(), _visitor(request)
        visitors, daily = app.state.request_visitors, app.state.request_daily
        with request_lock:
            if not visitors.try_start(today, visitor):
                return _request_error(429, "visitor_limit", n=settings.card_requests_per_visitor)
            if not daily.try_start(today):
                visitors.release(today, visitor)
                return _request_error(429, "daily_limit")

        def give_back() -> None:
            # Only a request that reached GitHub counts toward the limits.
            with request_lock:
                visitors.release(today, visitor)
                daily.release(today)

        if not github_slots.acquire(blocking=False):
            give_back()
            return _request_error(503, "unavailable")
        try:
            status = file_request(github(), req, today)
        except GITHUB_ERRORS as exc:
            give_back()
            # The type and HTTP status only: never GitHub's answer, the key or the request.
            code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            log.warning(
                "card request failed: %s%s", type(exc).__name__, f" status={code}" if code else ""
            )
            return _request_error(503, "unavailable")
        finally:
            github_slots.release()
        log.info("card request: %s", status)
        return {"status": status}

    @app.post("/api/sessions", status_code=201)
    def start_session(body: StartRequest, request: Request):
        sweep()
        today = today_fn()
        card = cards.get(body.card_id)
        if card is None or body.card_id not in models:
            return _error(404, "unknown_card")
        if freshness(card, today) == "stale":
            return _error(409, "stale")
        if not settings.api_key_present:
            return _error(503, "no_key")
        if app.state.spend.over(today):
            return _error(429, "limit")
        visitor = _visitor(request)
        with start_lock:
            if not app.state.visitors.has_room(today, visitor):
                return _error(429, "visitor", n=settings.conversations_per_visitor)
            if not app.state.daily.has_room(today):
                return _error(429, "limit")
            try:
                session = Session(today=today, cards=cards, models=models, card_id=card.id)
            except AgentError:
                return _error(409, "stale")
            app.state.visitors.try_start(today, visitor)
            app.state.daily.try_start(today)
        sid = store.add(Conversation(session=session, last_used_at=now_fn()))
        return {
            "session_id": sid,
            "card": card_summary(card, today),
            "opening": f"I'd like to check whether the {card.name} is worth it for me.",
            "intro": INTRO,
        }

    @app.post("/api/sessions/{sid}/messages")
    async def send_message(sid: str, body: MessageRequest):
        text = body.text.strip()
        today, now = today_fn(), now_fn()
        conv = conversation(sid)
        if conv is None:
            return _error(404, "expired")
        if not text or len(text) > settings.message_max_chars:
            return _error(422, "too_long", n=settings.message_max_chars)
        with store.lock:
            if conv.busy:
                return _error(409, "busy")
            if app.state.spend.over(today):
                return _error(429, "limit")
            if conv.messages_sent >= settings.messages_per_conversation:
                return _error(429, "message_limit")
            if (
                conv.last_message_at is not None
                and now - conv.last_message_at < settings.min_seconds_between_messages
            ):
                return _error(429, "too_fast")
            conv.busy = True
            conv.messages_sent += 1
            conv.last_message_at = now

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def put(item: tuple[str, str | None]) -> None:
            # Nobody may be listening any more (the tab closed): the reply still runs to the end.
            try:
                loop.call_soon_threadsafe(queue.put_nowait, item)
            except RuntimeError:
                pass

        def work() -> None:
            # The thread, not the stream, clears `busy`: a closed tab never leaves it locked.
            session = conv.session
            before = dict(session.tokens)
            streamed = []

            def on_text(piece: str) -> None:
                streamed.append(piece)
                put(("text", piece))

            try:
                reply = run_turn(session, text, client(), on_text=on_text)
                if not streamed and reply:
                    # A refusal or an apology is returned, not streamed: show it, never silence.
                    put(("text", reply))
                put(("done", None))
            except Exception as exc:
                # The type only: an error's message can carry an API response body or the
                # visitor's own text, and logs must hold neither.
                status = getattr(exc, "status_code", None) if isinstance(exc, APIError) else None
                log.warning(
                    "reply failed: %s%s", type(exc).__name__, f" status={status}" if status else ""
                )
                put(("error", None))
            finally:
                used = {k: session.tokens[k] - before.get(k, 0) for k in session.tokens}
                app.state.spend.add(today, cost_usd(used))
                with store.lock:
                    conv.busy = False
                    conv.last_used_at = now_fn()

        threading.Thread(target=work, daemon=True).start()

        async def events():
            while True:
                kind, piece = await queue.get()
                if kind == "text":
                    yield _event("text", {"text": piece})
                    continue
                if kind == "done":
                    left = settings.messages_per_conversation - conv.messages_sent
                    yield _event("done", {"finished": conv.session.finished, "messages_left": left})
                else:
                    yield _event("error", {"detail": MESSAGES["api_failed"]})
                return

        return EventSourceResponse(events())

    @app.get("/api/sessions/{sid}/result")
    def get_result(sid: str):
        conv = conversation(sid)
        if conv is None:
            return _error(404, "expired")
        if not conv.session.finished:
            return _error(409, "not_ready")
        result = build_result(conv.session)
        result |= {"baseline": BASELINE, "table_note": TABLE_NOTE, "disclaimer": DISCLAIMER_TEXT}
        return result

    @app.delete("/api/sessions/{sid}", status_code=204)
    def end_session(sid: str):
        sweep()
        conv = store.remove(sid)
        if conv is None:
            return _error(404, "expired")
        log_end(conv, "ended")
        return Response(status_code=204)

    app.frontend("/", directory=STATIC)
    return app


app = create_app(Settings.from_env(os.environ), default_client_factory)
