# Phase 6: Web app — design

Status: draft for Marzieh's approval · Date: 2026-12-16 · Plan source: [PLAN.md Phase 6](../../PLAN.md#phase-6-web-app), ADR-2

## Intent

Today the agent works only as a terminal chat. Phase 6 puts it on one web page so that:

- **a person in Canada** can pick one of the 5 cards, answer the agent's questions, and read an honest result (ranges, break-even, every assumption, sources, disclaimer) without installing anything;
- **a portfolio reviewer** can see the split this project is about: Claude asks and explains in the chat, code produces every figure in the results table.

Phase 8 will put this page on the public internet, where every conversation costs money from Marzieh's API key (about $0.10 US each). The design therefore includes cost limits from the start.

## Goals

- One page: pick a card, chat with replies streaming word by word, then see the results table below the chat.
- Reuse the Phase 5 agent unchanged (`Session`, the four tools, `run_turn`, `build_result`).
- Hard limits on cost and abuse: a daily spending limit, a daily cap of conversations, a cap per visitor, a cap of messages per conversation, message length and request size limits, a per-conversation speed limit.
- Usable with a keyboard alone; the results table has proper headers.
- Fully testable offline with the fake Claude client from Phase 5; no API key needed for tests.
- `fastapi dev` starts it locally, as the README says.

## Non-goals

- Hosting and deployment (Phase 8).
- Accounts, logins, saving results, or chats that survive a server restart.
- Comparing two cards, more cards, other languages.
- Browser-automation tests (Phase 7 adds them).
- Changing the agent's behaviour or wording (Phase 5 stands; small prompt polish noted after the live check stays deferred).

## Anti-goals (would make this a failure even if it works)

- The API key, or any secret, ever reaching the browser.
- A visitor (or a bot) able to run up an unbounded bill.
- Any figure on the page that did not come from the calculator.
- Text from the person or from Claude inserted into the page as HTML (cross-site scripting).
- A result shown without its disclaimer, assumptions and "compared with not having this card" sentence.

## Constraints (from PLAN.md and earlier phases)

- FastAPI with one plain HTML, CSS and JavaScript page; no JavaScript build step, no frontend framework (ADR-2).
- Minimal dependencies; each listed in PLAN.md's table with its reason.
- No user text in the system prompt (already true in Phase 5: user text goes only in user messages).
- Money as `Decimal` on the server; the page shows the strings the server sends and does no arithmetic.
- Tests before features; one branch `phase-6-web-app`; merged by PR after CI passes.

## Approaches considered

1. **Chosen: a thin FastAPI layer over the Phase 5 agent.** `run_turn` runs in a worker thread; its `on_text` pieces go through a queue to a Server-Sent Events (SSE) stream. The page builds the results table from JSON.
2. **Rewrite the tool loop in async style.** Rejected: it duplicates code that 400+ tests and a live check already prove, and two loops would drift apart.
3. **No streaming (send the whole reply at once).** Rejected: replies take 10–20 seconds, so the page would look frozen; PLAN.md asks for streaming.
4. **Server-rendered HTML templates for the result.** Rejected: needs Jinja2 (a new dependency); PLAN.md already promises a JSON result endpoint.

Layouts shown as mockups: side by side (A), one column (B), tabs (C). **Marzieh chose B.**

## Decisions made by Marzieh

- **Layout B:** one column. Card list, then the chat, then the result section, which appears below the chat when the result is ready and the page scrolls to it. Same layout on phone and laptop.
- **Daily cap: 100 conversations a day.**
- **Cap details (proposed, accepted):** a conversation counts when it starts; "Start over" counts as a new one; the count resets at midnight Toronto time; a conversation already started may finish after the cap is reached; the count lives in server memory (a restart resets it to 0); the number is a setting.
- **Daily spending limit: $10 a day** (after the builder check showed the worst case of one conversation is about $32, far above the typical $0.10). Worked out by the app from the tokens it uses; when reached, no new conversations and no new messages until the next Toronto day. A spending limit on the API key in the Anthropic Console (Phase 8) stays the last safety net.
- **At most 5 conversations a day per visitor**, counted by the visitor's IP address, kept only in memory, never logged or saved. Start over counts.
- **Result table: option A.** The table shows its own total row, plus a sentence explaining why it differs from the headline "most likely" figure (see the result section).
- **Page behaviour (proposed, accepted):** card list with fee and "last checked" date; replies stream word by word; follow-up questions allowed after the result, answers stay locked; at most 20 messages per conversation; messages at most 500 characters; at most 1 message every 2 seconds per conversation; keyboard use; plain-language errors; the API key stays on the server.

## The page

```text
┌──────────────────────────────────────────────────────────┐
│ Credit Card Value Agent                    [Start over]  │
│ Estimate for education only, not financial advice.       │
├──────────────────────────────────────────────────────────┤
│ 1. Pick a card                                           │
│   ○ RBC Avion Visa Infinite   $120 annual  checked Dec 11 │
│   ○ … (5 cards)                          [Start the check] │
├──────────────────────────────────────────────────────────┤
│ 2. Chat                                                  │
│   Agent: How would you most likely use your points?      │
│                     You: Flights, using the air chart.   │
│   [ Type your answer…                         ] [Send]   │
├──────────────────────────────────────────────────────────┤
│ 3. Your result: worth it            (appears when ready) │
│   Year 1 $1,568.66 to $2,233.16 · Year 2+ $287.16 to …   │
│   table: line | Year 1 | Year 2+ | Based on              │
│   break-even · without perks · assumptions · sources ·   │
│   "compared with not having this card" · disclaimer      │
└──────────────────────────────────────────────────────────┘
```

**1. Card list.** From `GET /api/cards`: name, issuer, annual fee, "last checked" date. Cards are radio buttons in a `<fieldset>` with a legend. An *aging* card (91–180 days) shows "Terms last checked on DATE; they may have changed." A *stale* card (over 180 days) is shown disabled with "Terms too old to give a verdict" (Phase 5 refuses it anyway). "Start the check" calls `POST /api/sessions`; once a chat starts, the card list is replaced by a line naming the chosen card.

**2. Chat.** When the session starts, the page sends the same opening message as the terminal chat ("I'd like to check whether the NAME is worth it for me.") and shows it as the person's message, so the agent's first question streams in straight away. The input is a labelled text box with a Send button; Enter sends, Shift+Enter is not needed (single line). While a reply streams, Send is disabled and the box says "The agent is replying…". The chat log is an ARIA live region (`aria-live="polite"`) so screen readers hear new replies; streaming text is announced once complete, not per word (builder's choice of technique). Under the box: "N of 20 messages left" once 5 or fewer remain.

**3. Result section.** Appears when the server reports the interview finished; the page fetches `GET /api/sessions/{id}/result`, builds the section, moves focus to its heading, and scrolls to it. Contents, in order:

- Heading with the verdict in words: "Worth it", "Not worth it", "It depends", or "Worth it if you pay your balance in full each month". Any warnings first, above the figures (the balance warning, the conditional warning, the aging-card warning). With the conditional verdict, the warning also gives `worst_case_with_balance`: "If you carry a balance, the worst case is $X a year." (*builder-check answer, my call: honest output.*)
- The two ranges: "Year 1: $1,568.66 to $2,233.16 (most likely $1,805.22)" and the same for year 2+ "a year".
- **The breakdown table** (`<table>` with `<caption>`, `<th scope="col">` for "Item", "Year 1", "Year 2 and later", "Based on", and `<th scope="row">` for each line label). A cell shows one amount when low = mid = high, otherwise "low to high". "Based on" shows *You told us* / *Card terms* / *Assumption* (from `basis`), and the line's `note` when present. A **total row** at the bottom gives the table's own totals (the sum of the lines above, from `breakdown.year1` / `breakdown.year2_plus`; shown as "low to high" when a used perk makes it a range, like the cells). Directly under the table: "This table uses your answers plus the assumptions listed below; perks you weren't asked about count as not used. The range at the top also allows for what we don't know, so its most likely figure can differ from this total." (Marzieh's choice A. Example from the live check: headline year 2+ most likely $523.72, table total $489.59; the $34.13 gap is the perks at their typical chance of being used.)
- **Break-even**, explained in words, because the live check showed Claude quoting it without explanation. When the three values are equal: "The card pays for itself once you spend about $X a month." Otherwise a short list, one line per point value, because each value can be missing on its own (*builder-check answer, my call*): "If your points are worth little: $L a month", "At a typical point value: $M a month", "If your points are worth a lot: $H a month", where a missing value reads "never pays for itself with your spending mix".
- **Without perks:** "Without counting any perks, year 2 and later: $L to $H a year."
- **Assumptions:** a list (the calculator's assumptions plus the fill-in notes such as "Travel spend: assumed $150 a month (typical), because it was not asked.").
- **Sources:** "Card terms last checked on DATE", each source URL as a link (`rel="noopener noreferrer"`, opens in the same tab).
- **Baseline sentence:** "These figures compare having this card with not having it." (RISKS R7.)
- **Disclaimer** (PROJECT.md text, without markdown markers).

The chat, above the result, stays usable for follow-up questions. When a follow-up reply arrives the page does not jump; the result stays where it is.

**Typed "restart".** The Phase 5 prompt tells people to "type restart" (and must stay unchanged). On the page, a message that is exactly `restart` (any case, spaces trimmed) is not sent to the server: the page treats it as the Start over button, confirmation included. "quit" needs nothing: closing the tab ends the chat. (*Builder-check answer, my call.*)

**Start over** (header button, always visible once a chat exists) asks "Start a new check? Your answers so far will be lost." (a native `confirm` is acceptable), then calls `DELETE /api/sessions/{id}` and shows the card list again. Starting the new chat counts toward the daily cap.

**Rendering Claude's text safely.** Claude writes light Markdown (`**bold**`, `- ` bullets, paragraphs, `> ` quotes in the disclaimer). The page renders only that subset by building DOM nodes (`textContent`, `createElement`); it never assigns any received text to `innerHTML`. Anything else shows as plain text. User messages are always plain text.

**Plain-language messages** (final wording polished with the `design:ux-copy` skill during the build):

| Situation | Message |
|---|---|
| Daily cap or daily spending limit reached | "The demo has reached today's limit. Please try again tomorrow." |
| Visitor's 5 conversations used | "You've reached today's limit of 5 checks. Please try again tomorrow." |
| 20 messages used | "This conversation has reached its message limit. Choose Start over to run a new check." |
| Sent too fast | "Please wait a moment before sending another message." |
| Too long | "Please keep messages under 500 characters." (also enforced by `maxlength` on the input) |
| Chat expired or server restarted | "This conversation has expired. Choose Start over to begin again." |
| Claude API failed | "Something went wrong on our side. Please try sending your message again." |
| Server not set up (no API key) | "The demo is not available right now." |

## The server

New package `src/ccva/web/`:

- `app.py`: `create_app(settings: Settings, client_factory, today_fn) -> FastAPI` builds the app; module-level `app = create_app(Settings.from_env(), default_client_factory, toronto_today)` for `fastapi dev`. Tests call `create_app` with the fake client and fixed dates.
- `store.py`: the in-memory conversations and the daily counter (below).
- `static/`: `index.html`, `app.js`, `style.css`, served by FastAPI at `/` (builder's choice of `StaticFiles` mount or `app.frontend()`, whichever the installed FastAPI supports).
- `pyproject.toml`: `[tool.fastapi] entrypoint = "ccva.web.app:app"` so `uv run fastapi dev` works.

Card records and value models are loaded once at startup (as `scripts/chat.py` does).

**Settings** (environment variables, read once at startup; defaults in brackets):

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | read only by the Anthropic client on the server; never sent anywhere else |
| `DAILY_CONVERSATION_LIMIT` [100] | conversations a day |
| `DAILY_SPEND_LIMIT_USD` [10] | estimated API spending a day, in US dollars |
| `CONVERSATIONS_PER_VISITOR` [5] | conversations a day from one IP address |
| `MESSAGES_PER_CONVERSATION` [20] | messages the person may send in one conversation, the automatic opening message included |
| `MESSAGE_MAX_CHARS` [500] | longest message |
| `MIN_SECONDS_BETWEEN_MESSAGES` [2] | per conversation |
| `CONVERSATION_IDLE_MINUTES` [30] | a conversation untouched this long is deleted |

"Today" is the date in `America/Toronto` (Python's `zoneinfo`; no new dependency). It is used for card freshness and for the daily counter.

### Endpoints

| Method and path | Body | Success | Errors |
|---|---|---|---|
| `GET /api/cards` | — | `200` list of `card_summary(card, today)` (id, name, issuer, fee, last_verified, freshness, sources) | — |
| `POST /api/sessions` | `{"card_id": str}` | `201 {"session_id": str, "card": card_summary, "opening": str}` | `404` unknown card, `409` stale card, `429` daily cap, daily spending limit or visitor limit, `503` no API key |
| `POST /api/sessions/{id}/messages` | `{"text": str}` (1–500 chars after trimming) | `200` SSE stream (below) | `404` unknown/expired, `409` a reply is already running, `422` empty/too long, `429` too fast, message limit or daily spending limit |
| `GET /api/sessions/{id}/result` | — | `200` result JSON (below) | `404` unknown/expired, `409` interview not finished |
| `DELETE /api/sessions/{id}` | — | `204` | `404` |

Error bodies are `{"detail": "<plain-language message from the table above>"}`; the page shows `detail` as is. Pydantic request models use `extra="forbid"`. Every request body is limited to 4 KB (FastAPI's `max_body_size` if the installed version has it; otherwise checked in code against the bytes received).

The session id is `secrets.token_urlsafe(32)` (unguessable). The page keeps it in a JavaScript variable only (no cookie, no local storage), so reloading the page starts fresh; that is acceptable for this demo.

### The SSE stream for one message

`POST /api/sessions/{id}/messages` checks the limits, takes the conversation's lock, counts the message, then streams. FastAPI's SSE support (`EventSourceResponse`, `ServerSentEvent`) is used. Events:

- `event: text`, `data: {"text": "<piece>"}` — each piece from `on_text`, in order.
- `event: done`, `data: {"finished": bool, "messages_left": int}` — the reply is complete; `finished` is `session.finished`, which tells the page to fetch the result (the first time it is true).
- `event: error`, `data: {"detail": "<plain message>"}` — the Claude API failed; the conversation stays usable (same as the terminal chat). The exception type and message go to the server log, never to the page.

Because the page must POST, it reads the stream with `fetch` and a stream reader, not `EventSource` (which only does GET).

**Bridging the thread:** the endpoint starts `run_turn(session, text, client, on_text=queue_put)` in a worker thread (for example `anyio.to_thread.run_sync`, or a thread plus an `asyncio.Queue` fed with `loop.call_soon_threadsafe`; builder's choice). The async generator yields `text` events from the queue until the thread finishes, then `done` or `error`. The conversation's lock is released when the thread finishes, not when the browser disconnects: if the person closes the tab mid-reply, `run_turn` still completes so the conversation history stays valid.

### Conversations in memory (`store.py`)

- `Conversation`: `session: Session`, `messages_sent: int`, `last_message_at`, `last_used_at`, `lock` (one reply at a time), `created_on` date.
- `Store`: `dict[str, Conversation]`, guarded by a `threading.Lock`. On every request it deletes conversations idle longer than `CONVERSATION_IDLE_MINUTES` (a conversation whose reply is running is never deleted).
- `DailyCounter`: `(date, count)`; `try_start(today) -> bool` resets the count when the Toronto date changes, refuses at the limit, otherwise adds one.
- `VisitorCounter`: `(date, {ip: count})`, the same reset rule, at most `CONVERSATIONS_PER_VISITOR` per IP. The IP is `request.client.host`. Behind a proxy in Phase 8 that is the proxy's address unless the server is told to trust forwarded headers; noted for Phase 8.
- `DailySpend`: `(date, dollars)`. After each reply, the tokens that reply used (the change in `session.tokens`) are priced and added. Prices for `claude-opus-5-5` per million tokens, as constants: input $4, output $20, cache read $0.20, cache write $5 (1.25 × input). It is an estimate: a reply served by a fallback model is priced the same, and the Console limit is the backstop. Checked before a conversation starts and before each message; a reply already running is allowed to finish, so the day can go over the limit by at most the replies running at that moment.

**Single process.** Conversations and the counter exist only in this process's memory, so the app must run as **one** server process. Noted for Phase 8.

### Logging (no personal data)

When a conversation ends (deleted, expired, or Start over), log one line: card id, number of messages, whether a result was reached, and the four token counts. Never log message text or the API key. This gives Phase 8 a cost record.

### Security headers

Every response sends `Content-Security-Policy: default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`. The page has no inline scripts or styles, so the policy holds. CORS is not enabled (the page and API share one origin).

## Dependencies

Add `fastapi[standard]` (includes the `fastapi` command and `uvicorn`, which `fastapi dev` needs) and `httpx` for tests if `fastapi[standard]` does not already bring it. Update PLAN.md's dependency table in the same commit, as the global rules require. Installed only into the project `.venv`.

## Testing

All offline, with FastAPI's `TestClient` and the Phase 5 `FakeClient` (scripted Claude turns):

- Card list: 5 cards, fields present, no secrets in the output.
- Start: unknown card `404`, stale card `409` (with a fixed date that makes a card stale), the 101st start in a Toronto day `429`, the counter resets the next Toronto day, the 6th start from one IP `429` while another IP still starts, no API key `503`.
- Spending: scripted replies with known token counts add the right dollar amount (hand-checked figure in the test); at $10 a new conversation and a new message both get `429`; the next Toronto day resets it.
- Result table: the total row equals `breakdown.year1` / `breakdown.year2_plus`, and the explaining sentence is in the result JSON or the page (builder's choice, tested either way).
- Messages: the SSE stream carries the scripted text in order then `done`; an API exception gives `error` and the next message still works; message 21 `429`; two messages within 2 seconds `429` (time injected, no sleeping); 501 characters `422`; a second message while a reply runs `409`; a body over 4 KB rejected; an expired conversation `404`.
- A full scripted conversation through the API reaches `finished: true`, and `/result` returns the verdict, both ranges, the breakdown lines with basis, break-even, value without perks, assumptions, sources, the baseline sentence and the disclaimer. Before the end, `/result` gives `409`.
- No user text reaches the system prompt: the fake client's recorded requests show the system prompt identical before and after messages.
- The API key never appears in any response body or header (test with a dummy key in the environment).
- Security headers present on `/` and on API responses.
- Static page: `GET /` returns the HTML; the HTML has the labelled input, the fieldset/legend, and no inline `<script>` content.

Manual checks before the PR (no browser automation until Phase 7):

- `uv run fastapi dev` starts the app per the README.
- Keyboard only: Tab reaches each card, Start, the input, Send, Start over and every source link; focus is visible.
- Accessibility review (`design:accessibility-review`) and security review (`security-review`) of the branch.
- **One paid live conversation through the page** (about $0.10), only with Marzieh's approval at that time.

## Review focus (failure modes most likely to bite)

1. The person closes the tab or loses connection mid-reply: the next message must still work (history valid, lock released).
2. Two tabs, or a double click, sending at the same time on one conversation: exactly one reply runs; the other gets `409`.
3. Markdown rendering with hostile text (`<img onerror=…>`, `javascript:` links) in Claude's reply or the person's message: shown as text, never run.
4. The daily counters (conversations, visitors, spending) at the Toronto midnight boundary and after a server restart.
5. A finished conversation whose result endpoint is called repeatedly, and follow-up messages after the result: answers stay locked; the result does not change.

## Left to the builder

- Visual styling (plain, readable, good contrast; no framework).
- Exact technique for the thread-to-SSE bridge and for announcing streamed replies to screen readers.
- `StaticFiles` versus `app.frontend()`.
- Module layout inside `ccva.web` beyond `app.py` and `store.py`.

## Docs to update in this phase

PLAN.md Phase 6 (as built, settings table, single-process note), the dependency table, README (status line, how to start the web app, the settings), and `.env.example` (remove the `ant auth login` hint: the server needs `ANTHROPIC_API_KEY`; add the optional settings).
