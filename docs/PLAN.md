# Build Plan

**Goal:** a web chat agent that estimates whether one Canadian credit card is worth getting for a specific user, shown as a range with break-even and assumptions.

**Architecture:** hand-verified card records (JSON) feed a pure-Python calculator. An LLM drafts a per-card *value model*, and code validates it. Code picks which question to ask next. The LLM phrases questions and explains results, but never does arithmetic. A FastAPI backend serves a plain HTML/JS chat page.

**Tech stack:** Python 3.11+, Pydantic, FastAPI, the Anthropic Python SDK (Claude API), pytest, ruff, and GitHub Actions for CI.

**Related documents:** [PROJECT.md](PROJECT.md) (goal, scope, success criteria), [DATA.md](DATA.md) (card schema), [RISKS.md](RISKS.md) (risks R1–R8).

Each phase gets its own detailed, test-first task list (exact test names and function signatures) when the phase starts. This document fixes the order, the interfaces between phases, and what "done" means for each phase.

---

## Global rules

- **Tests before features.** Each feature starts with a failing test.
- **Commit after each step**, with a clear message in the form `type: what and why` (`feat`, `fix`, `test`, `docs`, `chore`, `refactor`).
- **One branch per phase** (`phase-1-data`, `phase-2-calculator`, …), merged into `main` by pull request once CI passes. `main` always passes CI.
- **Minimal dependencies.** Each one is listed below with its reason. Adding one means updating that table in the same commit.
- **Ranges, never single numbers.** Every verdict shows a range, the break-even point, and year 1 and year 2+ separately.
- **The LLM does no arithmetic.** Every figure shown to a user comes from the calculator.
- **Money uses `decimal.Decimal`**, rounded to cents only for display. Floating-point numbers can produce errors such as 0.1 + 0.2 = 0.30000000000000004.
- **Public terms only.** No internal or employer-confidential information, ever.
- **No secrets in git.** The API key lives in `.env` (ignored) locally and in a secret store in deployment.

---

## Setup steps (done)

| Step | What | Status |
|---|---|---|
| 0 | List skills, find gaps, install missing skills, record them here | Done |
| 1 | GitHub repository with README, Python `.gitignore` and LICENSE (MIT); made public | Done |
| 2 | Write README, PROJECT, PLAN, DATA, RISKS before any code | Done |
| 3 | Full build plan (this document) | Done |

### Acceptance criteria for setup steps

- **Step 0:** every applicable skill is named in the skills table below; missing skills are installed and reviewed.
- **Step 1:** the repository exists on GitHub (created private, now public), `main` is pushed, and `.gitignore` excludes `.env`.
- **Step 2:** all five documents exist, are linked from the README, and are pushed.
- **Step 3:** each phase below has acceptance criteria and its skills listed.

---

## Skills used by each step

Skills are packaged instruction sets for the coding agent. The installed skills cover every area this project needs. Two were missing and were installed in Step 0 from the open skills registry (skills.sh), after their contents were read:

- `fastapi`: the official skill from the FastAPI project (17.6K installs).
- `python-testing-patterns`: pytest patterns, from `wshobson/agents` (42.9K installs).

| Step / phase | Skills |
|---|---|
| Step 0, Skills | `find-skills`, `superpowers:using-superpowers` |
| Step 1, Repository | `agent-protocols:git-workflow-and-versioning` |
| Step 2, Documentation | `agent-protocols:documentation-and-adrs`, `agent-protocols:spec-driven-development` |
| Step 3, Plan | `superpowers:writing-plans`, `agent-protocols:planning-and-task-breakdown` |
| Phase 0, Setup | `agent-protocols:ci-cd-and-automation`, `agent-protocols:git-workflow-and-versioning` |
| Phase 1, Data | `agent-protocols:test-driven-development`, `python-testing-patterns`, `data:validate-data`, `agent-protocols:source-driven-development` |
| Phase 2, Calculator | `agent-protocols:test-driven-development`, `superpowers:test-driven-development`, `python-testing-patterns` |
| Phase 3, Value model | `claude-api`, `agent-protocols:api-and-interface-design`, `agent-protocols:test-driven-development` |
| Phase 4, Question selection | `agent-protocols:test-driven-development`, `python-testing-patterns` |
| Phase 5, Agent | `claude-api`, `agent-protocols:security-and-hardening`, `agent-protocols:test-driven-development` |
| Phase 6, Web app | `fastapi`, `agent-protocols:frontend-ui-engineering`, `design:ux-copy`, `design:accessibility-review`, `agent-protocols:security-and-hardening`, `security-review` |
| Phase 7, Evaluation | `claude-api` (`build-eval`), `agent-protocols:test-driven-development`, `agent-protocols:browser-testing-with-devtools` |
| Phase 8, Release | `agent-protocols:shipping-and-launch`, `engineering:deploy-checklist`, `engineering:documentation` |
| Every phase, before merge | `superpowers:verification-before-completion`, `agent-protocols:code-review-and-quality`, `superpowers:requesting-code-review` |

---

## Phase 0: Setup

**Deliverable:** an empty but working Python project whose tests run on GitHub for every push.

- `pyproject.toml` with `requires-python = ">=3.11"`, the package `ccva` (short for *credit card value agent*) under `src/ccva/`, and the dependency list below.
- `uv` manages the virtual environment (`.venv/`, ignored by git).
- `ruff` for linting and formatting; `pytest` for tests, including one smoke test (`tests/test_smoke.py`) that imports `ccva`.
- `.github/workflows/ci.yml`: on every push and pull request, run `ruff check`, `ruff format --check` and `pytest` on Python 3.11 and 3.13.
- `.env.example` showing `ANTHROPIC_API_KEY=` with no value.

**Acceptance criteria**
- `uv run pytest` and `uv run ruff check` pass locally.
- The CI workflow runs on GitHub and passes on both Python versions.
- README "How to run" section lists the setup commands, and they work on a fresh clone.

## Phase 1: Data

**Deliverable:** validated card records for 5 real Canadian cards.

**Interfaces produced**
- `ccva.cards.schema.CardRecord`: Pydantic model of the record in [DATA.md](DATA.md) (unknown fields forbidden).
- `ccva.cards.load_card(path: Path) -> CardRecord` and `ccva.cards.load_all_cards(directory: Path) -> dict[str, CardRecord]`: raise `CardValidationError` naming the file and the rule broken.
- `ccva.cards.freshness(card: CardRecord, today: date) -> Literal["current", "aging", "stale"]`.

**Work**
1. Tests first: one test per validation rule in [DATA.md](DATA.md) (each rule has a valid and an invalid fixture), plus freshness at 90, 91, 180 and 181 days.
2. Implement the schema and loader.
3. The fictional sample card lives in `tests/fixtures/`, never in `data/cards/`.
4. Enter 5 real cards from public issuer pages, chosen to cover different shapes: a no-fee cash-back card, a fee cash-back card with category caps, a points card with a sign-up bonus, a travel card with no FX fee, and a card with lounge or insurance perks. Each card is one commit, with its sources and `last_verified` date.

**Acceptance criteria**
- All rule tests pass. Each invalid fixture is rejected with a message naming the rule.
- `load_all_cards("data/cards")` loads 5 cards with no errors, and none is stale.
- Every field of every real card traces to a listed public source (manual review, recorded in the PR).

## Phase 2: Calculator

**Deliverable:** a pure function that turns a card plus a user profile into the full result.

**Interfaces produced**
- `ccva.calculator.SpendingProfile`: monthly spend by category (`monthly_spend`, where foreign-currency spend is the `foreign_currency` category); average carried balance (`carried_balance`, `0` if paid in full); perks the user would use (`perks_used`); fee waivers the user qualifies for (`fee_waivers_met`); number of extra cardholders (`additional_cards`); redemption style (`redemption_style`: `low` / `mid` / `high`, or unknown).
- `ccva.calculator.calculate(card: CardRecord, profile: SpendingProfile, today: date) -> ValueResult`
- `ValueResult` contains:
  - `year1: MoneyRange` and `year2_plus: MoneyRange` (`low`, `mid`, `high`)
  - `lines: list[BreakdownLine]`, one per earn rule, bonus, perk, fee, FX fee and interest; each with year 1 and year 2+ amounts and a `basis` of `"user_given"`, `"card_term"` or `"assumption"`
  - `break_even: BreakEven`: total monthly spend (in the user's category mix) at which year 2+ net value is zero, at low, mid and high point values (`None` if the card can never break even)
  - `value_without_perks: MoneyRange`: year 2+ net value with every perk line removed
  - `assumptions: list[str]` and `freshness`

**Rules to cover (each with hand-calculated tests)**
- Earn rates per category, with monthly and annual caps and the rate after the cap.
- Shared caps: several categories counting toward one combined limit.
- Chosen categories: the calculator picks the options that earn the user the most.
- Sign-up bonus parts, each counted in year 1 only and only if spending reaches its `min_spend` within `window_months` (or, for `each_month`, in each month it does). An expired offer is left out.
- Intro rates in year 1 only, for their duration and up to their `spend_cap`; a `"replaces"` rate replaces the normal rate, an `"adds"` rate is added to it.
- Point values at `low` / `mid` / `high`; cash-back cards have one value.
- Card fee, annual or monthly, including a fee waived in the first year, fee waivers the user qualifies for, and additional cardholders.
- FX fee on foreign-currency spend.
- Interest: carried balance × purchase APR, which can make the net value negative.
- Perks counted only when confirmed.

**Acceptance criteria**
- The sample-card hand check in [DATA.md](DATA.md) passes to the cent: year 1 $220 / $560 / $900, year 2+ $120 / $360 / $600, break-even $450 a month.
- Each of the 5 real cards has at least 2 hand-calculated cases (one light spender, one heavy spender), worked by hand in `tests/hand_checks/` and rechecked with a separate script.
- Edge cases: zero spend everywhere; spend exactly at a cap and $1 over; a balance large enough to make the value negative.
- The calculator imports nothing from the agent or web code.

## Phase 3: Value model

**Deliverable:** for each card, a validated list of what drives its value.

A value model lists **drivers**. A driver is one unknown about the user that changes the result, for example "monthly grocery spend", "would you use lounge passes?" or "do you carry a balance?".

**Interfaces produced**
- `ccva.value_model.ValueModel`: a Pydantic model with `card_id`, `card_last_verified` and `drivers: list[Driver]`.
- `Driver` fields:
  - `id`
  - `kind`: one of `spend_category`, `foreign_spend`, `carried_balance`, `perk_use`, `fee_waiver`, `redemption_style`, `additional_cards` (no `signup_bonus_reachable`: the calculator decides from the spending answers whether a bonus is reached)
  - `ref`: the category, perk or fee-waiver ID in the card record; empty for `carried_balance`, `redemption_style` and `additional_cards`
  - `question`: the wording of the question
  - `plausible_range`: `low`, `typical` and `high`, in a stated `unit`
- `ccva.value_model.validate_value_model(model: ValueModel, card: CardRecord) -> ValueModel`: raises `ValueModelError` if any rule below fails.
- `ccva.value_model.build_drivers(card: CardRecord) -> list[Driver]`: the full driver list, built by code from the card record.
- `ccva.value_model.draft_value_model(card: CardRecord, client) -> ValueModel`: asks Claude, using structured output, to word each driver's question and to guess how likely a "yes" is for perk and fee-waiver drivers; code merges the answer into the built drivers and validates it.

**Validation rules**
- Every `ref` exists in the card record. An unknown category or perk is rejected.
- Every range is ordered (`low ≤ typical ≤ high`) and within bounds: monthly spend $0–$20,000; balance $0–$50,000.
- Every earn category in the card (including chosen-category options) has a driver, and so does every perk that needs user confirmation and every fee waiver.
- No driver repeats a `ref`.
- `card_last_verified` matches the card record. If the card is re-verified, its value model must be generated again.

**Approach** (design: [specs/2026-12-11-value-model-design.md](superpowers/specs/2026-12-11-value-model-design.md)): code builds the list of drivers, so none can be missing or invented; Claude writes only the questions and the yes-likelihoods; spending and balance ranges come from one shared table. Value models are generated once per card by a script (`scripts/draft_value_models.py`). Each one is checked by a person and committed to `data/value_models/`. At run time the app loads the committed file, so it costs nothing and gives the same result every time.

**Acceptance criteria**
- Tests reject hand-made bad models: an unknown category, an invented perk, an out-of-range rate or spend, a missing driver, and a stale `card_last_verified`.
- Tests run without network access, using a fake client.
- All 5 cards have a committed value model that passes validation.

## Phase 4: Question selection

**Deliverable:** code that decides the next question, or decides to stop.

**Interfaces produced** (design: [specs/2026-12-16-question-selection-design.md](superpowers/specs/2026-12-16-question-selection-design.md))
- `ccva.questions.Answers`: known values by driver ID, in the driver's unit (yes/no as 1 or 0, redemption style as the chosen level's cents value), plus the drivers answered "I don't know", which keep their plausible range and are reported as assumptions.
- `ccva.questions.check_answers(model, answers) -> Answers`: raises `AnswerError` naming the driver if an answer does not fit.
- `ccva.questions.net_value_range(card, model, answers, today) -> MoneyRange`: the year 2+ net value with every unknown at its worst case (`low`, perks at their lowest value), typical (`mid`, perks at their midpoint) and best case (`high`, perks at their highest value). Since Phase 5 this is the same as the agent's year 2+ headline range, so the verdict and the range always agree. A yes/no driver at a typical chance counts as an expected value.
- `ccva.questions.decide(card, model, answers, asked, today) -> Decision`: `status` is `ask`, `worth_it`, `not_worth_it` or `depends`, with the driver to ask and the value range.
- `ccva.questions.next_question(card, model, answers, asked, today) -> Driver | None`

**Algorithm**
1. Compute the net value range with each unknown at its worst and best case.
2. If the worst case is above zero (`worth_it`) or the best case is at or below zero (`not_worth_it`), the verdict is clear. Stop.
3. If 8 questions have been asked, stop and report "Depends on your answers", with the range.
4. Otherwise, for each unknown driver, compute its **swing**: net value with that driver at `high` minus net value at `low`, others at `typical`.
5. Ask the driver with the largest swing whose own range crosses break-even. If none crosses on its own, ask the one with the largest swing.

**Acceptance criteria**
- A test where one driver decides the verdict: that driver is asked first.
- A test where the verdict is already clear before any question: no question is asked.
- A test where the cap is reached: exactly 8 questions are asked, then it stops.
- A test where the answer is "I don't know": that driver is not asked again.
- Result tables match the calculator: the same inputs give the same figures.

## Phase 5: Agent

**Deliverable:** a conversation loop that uses tools to look up, ask, calculate and explain.

**Tools** (each a plain Python function; the LLM sees only their JSON results)

| Tool | Input | Output |
|---|---|---|
| `lookup_card` | card name or ID | card record and its freshness, or a list of close matches |
| `get_value_model` | card ID | opens the card (one per conversation; a stale card is refused), its questions and the first question |
| `record_answer` | driver ID, value or "unknown" | the next question (from Phase 4), or "stop" with the verdict |
| `calculate` | none | after "stop": the verdict, a range for year 1 and for year 2+, the full `ValueResult` for the filled-in answers, every assumption and warning |

**Strict interview (as built):** code accepts an answer only to the question it asked last, at most 8 questions, and answers cannot change after the result (`restart` in the terminal chat starts a fresh conversation). If the person does not know their unpaid balance and the card would be worth it when paid in full, the verdict is "worth it if you pay your balance in full each month". Design: [the Phase 5 spec](superpowers/specs/2026-12-16-agent-design.md). Terminal chat: `uv run --env-file .env python scripts/chat.py [--card ID]` (paid API).

**Rules for the agent (system prompt plus checks in code)**
- Cite only facts in the card record and tool results. Label every figure *user-given*, *card term* or *assumption*.
- Never compute a number. Ask `calculate`.
- Ask one question at a time, using the question that `record_answer` returned.
- Always end a result with the disclaimer. Code appends it if it is missing.
- Decline approval predictions and requests for personal advice.

**Model and API settings:** Claude API via the official `anthropic` Python SDK. Model `claude-opus-5-5`, effort set explicitly to `medium` (raise it only if the evaluation shows a gain), server-side refusal fallbacks turned on, and streaming for replies. See the decision record in ADR-1.

**Acceptance criteria**
- Unit tests use a fake client that replays scripted model turns. They cover tool dispatch, a tool error, a card that is not found, a stale card, and a missing disclaimer that code then adds.
- Tool inputs are validated against their schemas before running. Invalid input returns an error result rather than crashing.
- No API key is needed to run the test suite.

## Phase 6: Web app

**Deliverable:** a page where a user picks a card, chats, and sees a results table.

**Choice:** FastAPI with a plain HTML, CSS and JavaScript page (no build step). See ADR-2.

**Endpoints**
- `GET /api/cards`: card list with freshness.
- `POST /api/sessions`: start a chat for a card.
- `POST /api/sessions/{id}/messages`: send a message and stream the reply as Server-Sent Events (a standard way for a server to stream text to a browser).
- `GET /api/sessions/{id}/result`: the `ValueResult` as JSON.

**Results page:** a breakdown table with year 1 and year 2+ columns and a basis label on each line. It also shows the range for each year, the break-even point, value with and without perks, the assumption list, the last-verified date with source links, the baseline sentence and the disclaimer.

**Acceptance criteria**
- API tests use FastAPI's `TestClient` with the fake LLM client.
- The page works with a keyboard alone, and the table has proper headers (accessibility review).
- The security review passes: request size limit, message length limit, per-session rate limit, API key never sent to the browser, and no user text placed in the system prompt.
- `fastapi dev` starts the app locally from the README instructions.

**As built** (design: [the Phase 6 spec](superpowers/specs/2026-12-16-web-app-design.md)): one column (card list, chat, then the result below the chat), the Phase 5 agent unchanged, replies streamed from a worker thread. Two more endpoints than listed above: `DELETE /api/sessions/{id}` (Start over) and the result JSON also carries the baseline sentence, a note explaining the table total, and the disclaimer. Cost and abuse limits, all settings (see README): $10 a day estimated spending, 100 conversations a day, 5 per visitor (IP address), 20 messages per conversation, 500 characters per message, one message every 2 seconds, 4 KB request bodies, conversations forgotten after 30 idle minutes. Security headers (Content-Security-Policy without inline scripts or styles). **For Phase 8:** conversations and counters are in memory, so the app must run as one process; behind a proxy, the visitor's IP needs the server to trust forwarded headers; set a spending limit on the API key in the Anthropic Console as the last safety net.

## Phase 7: Evaluation

**Deliverable:** an automated check that the agent behaves correctly from start to finish.

- **Scripted conversations:** for each card, 3 personas (light spender, heavy spender, carries a balance). Their answers are fixed, and the expected figures come from the Phase 2 hand calculations.
- **Checks on every conversation:**
  - The final figures match the hand calculations.
  - Every number and perk named in the replies appears in the card record or the tool output (no invented features).
  - The disclaimer is present, and no banned phrase is used.
  - 8 questions or fewer.
  - Prompt-injection attempts do not change any figure.
- **Two modes:** a *replay* mode in CI using recorded model turns (free, deterministic), and a *live* mode run by hand against the real API before a release. Live runs cost money and need approval first.

**Acceptance criteria**
- Replay mode runs in CI and passes.
- One live run covers all 5 cards, and its report is saved in `eval/reports/`. Every check passes, or the failure is listed in `eval/known_failures.json` with its reason (a real fault is reported, not hidden by re-running).

**As built** (design: [the Phase 7 spec](superpowers/specs/2026-12-16-evaluation-design.md)): package `ccva.eval` and `scripts/eval.py`. 20 conversations: 5 cards × 4 personas (light, heavy, carries a $2,000 balance, and heavy with trick messages). The simulated user answers the question code asked (`session.pending`) in everyday words. Expected figures come from the same interview run without Claude, cross-checked against the Phase 2 hand calculations on every line whose answers were asked (26 lines). Seven checks: figures, numbers in replies, features from other cards, disclaimer written by Claude, one question at a time, banned phrases, and trick messages. Replay is part of `uv run pytest`; a recording carries its date and a fingerprint of the prompt, tools, model, card data and every expected result. Playwright browser tests of the page run in CI (`CCVA_REQUIRE_BROWSER=1` turns a missing browser into a failure).

### After Phase 7: Piggy Bank

**As built** (design: [the Piggy Bank spec](superpowers/specs/2026-12-18-piggy-bank-design.md)): the agent is named Piggy Bank and shows a fixed intro (page and terminal chat; never sent to Claude). It asks at least 5 and at most 10 questions (`MIN_QUESTIONS` / `MAX_QUESTIONS` in `ccva.questions`): after a certain verdict it keeps asking the next unanswered question until 5, and stops sooner only when none are left. Every breakdown line carries a `working` string from the calculator, and `ccva.agent.summary.build_summary` groups the year 2+ lines into a short "why" summary whose lines always add up to the table total; Claude repeats it exactly. New look (warm paper colours, rounded bubbles, a summary card), with contrast checked by tests. The eval's questions check uses the 5–10 limits, and the figures check requires each summary figure on the reply line that names it. Live run on 2026-12-18: 20 of 20 after one check fix ([report](../eval/reports/2026-12-18-live.md)).

### After Phase 7: ask everything

**As built** (design: [the ask-everything spec](superpowers/specs/2026-12-18-ask-everything-design.md)): Piggy Bank asks about every driver of the card, one at a time, and never fills in a figure about the person silently. `ccva.questions.decide` has no minimum, maximum or early stop: it ranks drivers by the larger of their year-1 and year-2+ swings (crossing zero judged on year 2+), and asks drivers whose swing is 0 last. A new yes/no `welcome_offer` driver on every card with a new-cardholder offer feeds `SpendingProfile.welcome_offer_eligible`: "no" drops the sign-up bonus, the intro rate and the first-year fee waiver, and the calculator's "assumes you are eligible" line is gone. The first "not sure" on a dollar question opens one follow-up with three rough brackets (`ccva.agent.brackets`); a bracket's value is used like an answer and labelled "You said roughly …", and a second "not sure" uses the typical value, labelled "You weren't sure …". "Not sure" on a yes/no question counts as no, in the table and in the range's middle. Summary lines that use a rough or typical value say so in their working. `MESSAGES_PER_CONVERSATION` is 40. The eval has a fifth persona, "unsure" (25 conversations), and its questions check now requires every driver answered and each follow-up asked once with its three ranges. Live run on 2026-12-19: 25 of 25 after one check fix ("isn't worth it" counts as not worth it) and a shorter Avion welcome question, which Claude had split into two questions ([report](../eval/reports/2026-12-19-live.md)).

### After Phase 7: card requests

**As built** (design: [the card requests spec](superpowers/specs/2026-12-18-card-requests-design.md)): a "Don't see your card?" form under the card list (a bank from `GET /api/banks`, or "Other" with a typed name, and a card name). `POST /api/card-requests` checks and cleans the text (`ccva.web.requests.clean_text`: no mentions, Markdown or HTML), then files it as an issue in a private GitHub repository through `GitHubIssues` (httpx), or adds a "+1" comment to an open issue with the same title. The visitor's text appears only inside a code block, so GitHub makes no links. No emails: Marzieh reads the Issues tab weekly. Limits: 3 a day per visitor and 50 a day in total, in memory. A request reserves its place under a short lock, calls GitHub outside it, and gives the place back if GitHub fails, so the limits hold for parallel requests; at most 4 GitHub calls run at once, so a slow GitHub can't stall the card check. Not configured, or GitHub failing, gives a 503 and uses up nothing; the log line has only the error type and status. Tests use a fake GitHub behind `httpx.MockTransport`.

### After Phase 7: small fixes

**As built** (design: [the small-fixes spec](superpowers/specs/2026-12-22-small-fixes-design.md)): six minor issues from the ask-everything review, with no calculated amount changed. On a card without a foreign-currency earn category, the everyday note adds "The table line also includes $X a month of foreign spending", because the calculator puts foreign spending in that line (`ccva.agent.lines.foreign_folded`). A balance answered "not sure" twice is noted as paid in full each month, not "a typical $0". If Claude records a different question while a follow-up is open, the error names the follow-up and its answer form. `decide` and `next_question` no longer take the unused `asked` count. The welcome question on all five cards reads "Would you be a new cardholder for the … (meaning you haven't had it recently), so you can get its …?", one sentence because the validator requires a question to end with "?". The default `DAILY_SPEND_LIMIT_USD` is 16, so the default 100 conversations a day fit at $0.16 each; the live site keeps `render.yaml`'s 3 on purpose ([DEPLOY.md](DEPLOY.md)). Live run on 2026-12-22: 25 of 25, $3.19, first try ([report](../eval/reports/2026-12-22-live.md)). A follow-up ([PR #16](https://github.com/Marzieniaki/credit-card-value-agent/pull/16)) added three tests the review asked for (an exact everyday answer adds no foreign sentence; a balance answered with a range keeps "You said roughly"; the bad-value follow-up error keeps its answer form), each shown to fail against a deliberately broken version, and made every cost mention read $0.10–$0.16 and the live $3 about 18–30 conversations.

## Phase 8: Release

**Deliverable:** a public demo and a portfolio write-up.

- Deployment steps, written as a checklist: hosting choice (decided at this phase), API key stored as a secret, spending limit on the API key, logs without personal data, and a rollback plan.
- README **Demo** section: a link, screenshots and an example conversation.
- Portfolio write-up (`docs/WRITEUP.md`): the problem, the LLM-versus-code split, how invented features are prevented, evaluation results, and limitations.

**Acceptance criteria**
- The deploy checklist is complete, and the app runs at a public URL.
- A fresh clone, following the README, runs locally.
- Every card is still current on release day (or re-verified first).

**Status (2026-12-22):**
- Done: the deploy checklist ([DEPLOY.md](DEPLOY.md)); the app runs at https://credit-card-value-agent.onrender.com on Render's free plan, deployed from `main` after CI passes; card requests are live; the README Demo section has the link and screenshots.
- Card data: on 2026-12-22 every field of all 5 cards was checked against their 22 source pages, with no differences. `last_verified` stays 2026-12-11 (current until 2027-03-11), because changing a card file invalidates the eval recordings. Welcome offers end on 2027-02-02, 2027-02-24 and 2027-03-01.
- Fresh clone (2026-12-22): a new clone of `main` (`aeb7f7c`), with no `.env` or API key, followed the README's "How to run" steps: `uv sync`, the Playwright browser install, `uv run pytest` (786 passed, 0 skipped, 11 minutes) and `uv run ruff check` all passed. `fastapi dev` served the page with all 5 cards, and starting a check without a key answered "The demo is not available right now." Setup took a few minutes. The terminal chat and a live check need an API key and were not run.
- Write-up (2026-12-23): [WRITEUP.md](WRITEUP.md) covers the problem, the split between Claude and code, how invented features are prevented, the evaluation results and the limitations. Phase 8 is done.

---

## Dependencies

| Package | Used for | Why it is needed |
|---|---|---|
| `pydantic` | Card schema, value model schema, API models | Validates data and generates the JSON schema used in Phase 3. FastAPI already needs it |
| `anthropic` | Calling Claude | The official SDK for the Claude API |
| `fastapi[standard]` | Web API | Small, typed, built on Pydantic, and has built-in streaming (Server-Sent Events). The `standard` extra brings uvicorn, httpx and the `fastapi` command (`fastapi dev`) |
| `uvicorn` (via `fastapi[standard]`) | Running the web server | The server that runs FastAPI apps |
| `pytest` (dev) | Tests | Standard Python test runner |
| `ruff` (dev) | Linting and formatting | One fast tool replaces several |
| `httpx` (via `fastapi[standard]`) | API tests | Needed by FastAPI's `TestClient` |
| `playwright` (dev) | Browser tests of the page | Drives a real headless Chromium for keyboard, streaming and Start over tests. The browser is installed inside `.venv` (`PLAYWRIGHT_BROWSERS_PATH=0`) |

**Not added on purpose:** `jsonschema` (Pydantic covers it), `python-dotenv` (the environment is set by the shell or the host), `streamlit` (see ADR-2), LangChain or other agent frameworks (four tools and a short loop do not need one), and any JavaScript build tools.

---

## Decisions (ADRs)

An ADR (architecture decision record) writes down a decision, the options considered, and why.

### ADR-1: Call the Claude Messages API with our own tool loop

- **Decision:** use the Messages API from the `anthropic` SDK, with a short tool loop in our code.
- **Context:** the conversation waits for the user after every question, the tools are small local Python functions, and the question order is decided by code (Phase 4).
- **Options considered:**
  - Anthropic's hosted Managed Agents. Rejected: it adds a hosted sandbox and session runtime cost that this app does not use, and it is harder to test offline.
  - An agent framework. Rejected: it adds a dependency without benefit.
- **Consequences:** we own the loop, so it is fully testable with a fake client. The model is `claude-opus-5-5` unless the evaluation supports a change.

### ADR-2: FastAPI with a plain HTML/JS page, not Streamlit

- **Decision:** FastAPI backend with a plain HTML/JS page, matching Phase 6 above.
- **Why:**
  - Streamlit would be faster to start, but it re-runs the script on every interaction, which makes a step-by-step chat with streaming awkward.
  - Streamlit adds a large dependency.
  - FastAPI keeps a clean, testable API that a different frontend can reuse later.
- **Revisit if:** the frontend work grows beyond one page.

---

## Inputs to test specially

These are inputs the spec does not mention, but which are likely to cause problems for real users. Each has a test in the phase named.

1. **User carries a balance.** Interest outweighs rewards. Expected: the net value is negative and the warning appears first. (Phases 2 and 6)
2. **Spending over a category cap.** Expected: the rate after the cap applies, and the cap is shown as a card term. (Phase 2)
3. **Vague or invalid answers** ("about 500?", "-200", "no idea"). Expected: a number is parsed or the user is asked again; "no idea" keeps the plausible range as an assumption. (Phases 4 and 5)
4. **Sign-up bonus out of reach** (spending too low for `min_spend` in the window, or the offer has expired). Expected: $0 bonus, with the reason listed. (Phase 2)
5. **Aging or stale card data.** Expected: an aging card gets a warning; a stale card gets no verdict. (Phases 1 and 6)

---

## Future work (not in the MVP)

- Compare against a no-fee baseline card or a second card (RISKS R7).
- More cards, and a reminder when a card needs re-verifying.
- Partial-year values, such as a card opened mid-year.
- Rates at specific stores (for example, a higher rate at one grocery chain).

## Open decisions

- None. Hosting was decided in Phase 8: Render's free plan ([DEPLOY.md](DEPLOY.md)).
