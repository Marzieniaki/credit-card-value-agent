# Phase 5 design: the agent

Status: draft for approval · 2026-12-16 · builds on [PLAN.md](../../PLAN.md) Phase 5 and ADR-1, [PROJECT.md](../../PROJECT.md), and Phases 2–4

## Intent

The agent is the part a person talks to. It interviews them about **one card**, one question at a time, then explains whether the card is worth it for them. It is the project's showcase of the split in PROJECT.md: **Claude talks, code decides.** Claude understands replies and phrases things naturally; code chooses the next question (Phase 4), does all arithmetic (Phase 2), and enforces every rule that matters.

## Goals

- A conversation loop around the Claude Messages API with four tools: `lookup_card`, `get_value_model`, `record_answer`, `calculate` (PLAN.md Phase 5, ADR-1).
- A **strict interview** (chosen by Marzieh): only the question code has asked can be answered; anything else the person volunteers is not recorded; the result is final (they can ask about it, but changing an answer means starting over).
- An honest result: verdict, year 1 and year 2+ ranges, break-even, every assumption, the card's last-verified date, and the disclaimer (PROJECT.md "Honest output").
- A terminal chat script so Marzieh can try the agent before the Phase 6 web page.
- A test suite that runs with no API key and no network, using a fake client that replays scripted model turns.

## Non-goals

- No web page or HTTP API (Phase 6). No saved sessions between program runs.
- **Starting over is not a tool (my call, from the builder check).** `chat.py` has a `restart` command that creates a fresh `Session` (history stays append-only: a new object, nothing edited); Phase 6 will add a button. The prompt tells the person to type `restart` (or use the button) and never pretends to reset anything itself.
- No changing answers after the result, no comparing cards (PROJECT.md non-goal), no approval predictions, no personal advice.
- No evaluation harness or recorded live conversations (Phase 7).

## Anti-goals (a failure even if the code works)

- Claude states a number that no tool returned, or a perk, rate or fee that is not in the card record.
- An answer is recorded for a question that was not asked, or more than 8 questions are asked.
- A result without the disclaimer, or a verdict for a stale card.
- The API key appears in code, logs, prompts or git; or user text is placed in the system prompt.
- A paid API run without Marzieh's approval.

## Approaches

| | How the conversation runs | Trade-off |
|---|---|---|
| **X. Claude runs the interview through tools (chosen by Marzieh)** | Every user message goes to Claude; Claude calls `record_answer` with the value it understood and gets the next question back; code rejects anything that breaks the rules | Handles real conversation ("what counts as a grocery store?", "um, maybe 400?"); matches ADR-1 and Phase 7's replay tests. Costs a little per turn. |
| Y. Code runs the interview, Claude only reads replies | Code shows each question verbatim; Claude turns replies into numbers (structured output) and writes the final explanation | Cheaper and strict by construction, but barely an agent, side questions need special handling, and it departs from the plan the later phases rely on. |
| Z. Claude chooses the questions | Free chat | Against the project's core idea that code picks the question that could change the verdict. Ruled out. |

## Decisions made with Marzieh

- Approach **X**, **strict interview (A)**.
- **Balance unknown → conditional verdict.** If the person answers "don't know" to the unpaid balance, code also checks the verdict as if they paid in full every month. If that verdict is `worth_it`, the interview stops with: "Worth it if you pay your balance in full each month. If you carry a balance, interest will likely outweigh the rewards." Otherwise questions continue as in Phase 4. (If the pay-in-full verdict were `not_worth_it`, Phase 4's best case already includes a zero balance, so the verdict would already be clear.)
- **When the balance rule is checked (my call, from the builder check):** after **every** answer once the balance is "don't know", not only right after it. The builder ran the real Phase 4 code: right after the balance question the pay-in-full check is always still `ask`, but checked after each later answer it fires on every card after 2 to 6 questions.
- **What the result shows when it fires (my call):** the headline range is the Phase 4 range **with the balance set to 0**, labelled "if you pay in full each month", so it never contradicts the verdict. Next to it, the warning and the worst case with the balance unknown (Phase 4's own range low end), labelled "if you carry a balance of up to $5,000".

## The design

### Package

`src/ccva/agent/` (`ccva.agent`). It imports `ccva.cards`, `ccva.calculator`, `ccva.value_model`, `ccva.questions`; nothing imports it back. Only the loop module touches the client object, and the package never imports `anthropic` (the client is passed in, as in Phase 3); the terminal script creates the real client.

- `session.py`: the conversation state, owned by code.
- `tools.py`: the four tools: JSON schemas for Claude, input validation, and the Python functions.
- `prompt.py`: the fixed system prompt and the disclaimer text.
- `loop.py`: `run_turn`, the tool loop.
- `scripts/chat.py`: terminal chat.

### Session state (`Session`)

A plain Python object, one per conversation, holding:
- `today: date`; `cards: dict[str, CardRecord]`; `models: dict[str, ValueModel]` (loaded once from `data/`).
- `card_id: str | None`: the open card. A session can start with a card already chosen (Phase 6 picks it from a list) or without one (the person names it in chat).
- `answers: Answers` (Phase 4), `asked: int`, `pending: str | None` (the driver id currently asked).
- `decision: Decision | None`: the latest Phase 4 decision; `conditional: bool` (the balance rule above fired).
- `finished: bool`: true once the interview has stopped; `calculate` is only allowed then.
- `messages: list`: the Claude conversation history, **append-only**. Every assistant response is appended exactly as returned (all content blocks, including thinking blocks), and tool results are appended as the next user message. Nothing earlier is ever edited or removed (required by the model's preserved thinking).

### The tools

Every tool input is validated against its schema by a Pydantic model before the function runs. Invalid input, or a rule broken, returns a tool result with `is_error: true` and a plain message for Claude ("That question was not asked. The current question is spend:grocery."); it never raises out of the loop. Results are JSON; money as strings with two decimals.

| Tool | Input | What code does | Returns |
|---|---|---|---|
| `lookup_card` | `query: str` (1–100 chars) | Case-insensitive match on id and name: an exact id or a single name match is "found"; otherwise up to 5 close matches (substring or `difflib`) | Found: id, name, issuer, fee, last-verified date, freshness, source URLs. Else: list of matches, or none |
| `get_value_model` | `card_id: str` | Opens the card for this session if none is open (a session can open only one card; another id is an error). A **stale** card: error, no interview (DATA.md: no verdict). Then runs Phase 4 `decide` with no answers | The card's drivers (id, question, unit, plausible range) and the **first question**: driver id, question text, unit, and what form the value takes |
| `record_answer` | `driver_id: str`, `value` (see below) | Must equal `pending`, else error. Converts and checks the value (Phase 4 `check_answers`). Adds it, `asked += 1`, runs `decide`, applies the balance rule, sets `pending` or `finished` | Next question (as above), or `stop` with the verdict status and the value range |
| `calculate` | none | Only when `finished`; else error | The result (below) |

`value` by driver unit (one JSON schema with `anyOf`, checked again in code):
- `dollars_per_month`, `dollars`: a number ≥ 0.
- `chance` (perks, fee waivers): `true` / `false`.
- `cents_per_point` (redemption style): `"low"`, `"mid"` or `"high"`, mapped to the card's point values. The question returned for this driver lists what each level means, taken from the card's `valuation_basis`.
- `cards`: an integer 0–10.
- or the string `"unknown"` for "I don't know" (adds the driver to `dont_know`; still counts as asked).

### The result (`calculate`)

- **Profile:** known answers as given. Every driver not known (never asked because the verdict was already clear, or "don't know") takes its **typical** value, except yes/no drivers, which count as **no** (perk not used, waiver not met), the conservative choice for a single profile. Each such fill-in is listed as an assumption, for example "Grocery spend: we assumed $600 a month (typical), because it was not asked." The Phase 4 range already reflects the full uncertainty of these drivers.
- **Year 1 and year 2+ ranges (chosen by Marzieh: a range for each year).** Both years get a range the same way, so the result never shows a single number while anything is still uncertain (PROJECT.md "Honest output"), and the perks' own value ranges are shown here:
  - **low** = every unknown driver at its bad end, valued at the calculator's `low` level (perks at their lowest value);
  - **mid** = every unknown at typical (expected value for yes/no chances), at the calculator's `mid` level;
  - **high** = every unknown at its good end, at the calculator's `high` level (perks at their highest value).
  - Bad and good ends are found per year exactly as in Phase 4 (each unknown tried at its low and high end, others typical). This needs a small extension in `ccva.questions`: `value_at` and the range function take the year (`year1` or `year2_plus`) and the calculator level (`low`, `mid`, `high`). **Changed after the final review (chosen by Marzieh, option A):** Phase 4's verdict now uses these same levels for year 2+, so the verdict and the year 2+ range are the same figures and can never disagree. "Worth it" holds only if the card is still worth it with every perk at its lowest value; "not worth it" only if it is still not worth it with every perk at its highest.
  - Worked example (RBC Avion; balance paid in full, travel $150, everything else $2,280, foreign $100 a month, points redeemed the usual way, no extra cards; the two perks not asked): year 1 **$708.10 to $873.10**, year 2+ **$158.10 to $323.10**. Low: neither perk used. High: both used at their highest value ($120 DashPass + $45 Petro-Canada). Year 1 adds the 55,000-point welcome bonus ($550).
  - The referee test from Phase 4 is extended: for all 5 cards and both years, the low end equals the minimum over every combination of ends at the `low` level, and the high end the maximum at the `high` level.
  - A single number appears only when nothing is uncertain: every question answered and no perk in use with a value range.
- The breakdown table (`ValueResult`) comes from the fill-in profile above, so each line has one clear basis; the ranges above are the headline figures.
- **Returns:** the verdict (`worth_it`, `not_worth_it`, `depends`, or the conditional wording), the year 1 and year 2+ ranges above, and the full Phase 2 `ValueResult` for the fill-in profile: every breakdown line with its basis, break-even, value without perks, the calculator's assumptions, freshness. Plus the card's last-verified date and source URLs, and the fill-in assumptions above.
- **Aging card** (91–180 days): the result includes the warning "Terms last checked on DATE; they may have changed" (DATA.md).
- **Carried balance above 0:** the result includes "Interest usually outweighs any rewards" (PROJECT.md), which the prompt tells Claude to say first.

### The system prompt (`prompt.py`)

Fixed text; no user text is ever placed in it (PLAN.md Phase 6 security rule, applied now). It tells Claude:
- Its job: interview the person about one Canadian card, then explain the result. Public card terms only; not affiliated with any issuer.
- Strict interview: ask only the question `record_answer` / `get_value_model` returned, one at a time, in the card's wording (light rephrasing allowed, no new facts). If the person volunteers other information, do not record it; say it will come up if it matters. It may answer questions about what a question means, using only the card record.
- Never compute or estimate a number; every figure comes from a tool, labelled *user-given*, *card term* or *assumption*.
- After `stop`, call `calculate` and explain: verdict first; the balance warning first if present; year 1 vs year 2+; the range; break-even; the main assumptions; last-verified date. Then end with the disclaimer, word for word.
- Decline credit-approval predictions and personal financial advice; decline to change answers after the result (offer to start over instead).

### The loop (`run_turn`)

`run_turn(session: Session, user_text: str, client, on_text: Callable[[str], None] | None = None) -> str`

1. Append the user message to `session.messages`.
2. Call the model (streaming), passing each text delta to `on_text` as it arrives. Request settings: model `claude-opus-5-5`; effort `medium` (set explicitly); server-side refusal fallbacks on (`fallbacks: "default"`); the four tools; the system prompt and tools marked for prompt caching (they never change within a conversation); `max_tokens` 8000.
3. Append the full assistant response to `session.messages`.
4. If the response used tools: run each tool in order, append all results as one user message, and go back to step 2. At most **10 model calls per turn**; past that, stop and return an apology ("Something went wrong on my side; please try again.").
5. If the response was refused (`stop_reason == "refusal"`), return a short message that the request could not be completed.
6. Otherwise return the assistant's text for this turn.

**Disclaimer, enforced in code:** if `calculate` ran during this turn and the final text does not contain the disclaimer (exact text from PROJECT.md), code appends it (a blank line, then the text) to the returned text and passes it to `on_text`. The appended text is not added to `session.messages` (history stays exactly what the model produced).

**Opening the conversation:** if the session starts with a card chosen, the first `run_turn` is called by the caller with a fixed opening line ("I'd like to check whether the <card name> is worth it for me."). Otherwise the person's first message names the card.

### Terminal chat (`scripts/chat.py`)

`uv run --env-file .env python scripts/chat.py [--card ID]`: loads data, creates a `Session` and the real client, prints a one-line cost notice, then reads lines from the terminal and prints streamed replies until the person types `quit`; `restart` starts a fresh session for the same card (or no card). It prints the tokens used at the end. Every run calls the paid API: **run only with Marzieh's approval.**

## Tests (all offline)

- **Fake client** that replays scripted model turns (text blocks, tool-use blocks, stop reasons) through the same interface the loop uses, recording every request.
- **Tools, called directly:** lookup exact / by name / close matches / none; opening a stale card (error); opening a second card (error); `record_answer` for a non-pending driver (error), a bad value per unit (error), `"unknown"`; the 8-question cap; `calculate` before the interview ends (error); the conditional balance verdict on a real card; fill-in assumptions listed; aging warning; balance warning.
- **Loop with the fake client:** tool dispatch end to end (lookup → value model → answers → calculate → explanation); a tool error goes back to Claude and the loop continues; a card not found; a stale card; a missing disclaimer that code appends (and a present one that is not duplicated); invalid tool input returns an error result instead of crashing; the 10-call limit; a refusal; history stays append-only (earlier messages unchanged after a turn).
- **Request settings:** model, effort `medium`, fallbacks, tools and system prompt as specified; the system prompt contains no user text.
- **No key needed:** the suite runs with `ANTHROPIC_API_KEY` unset; no module under `src/ccva/agent` imports `anthropic`.

## Live check (paid, needs approval)

After the tests pass: one short terminal conversation per approved card (Marzieh chooses), to confirm the real model follows the rules. Estimated a few cents per conversation; the script prints the real token use.

## Left to the builder

- The exact SDK calls for streaming with tools, fallbacks and prompt caching, taken from the current Anthropic SDK documentation (not from memory).
- The prompt's exact wording, within the rules above.
- How close matches are ranked in `lookup_card`.
- Updating PLAN.md Phase 5 (tools now open the card and enforce the strict interview; the balance rule) in the same branch.
