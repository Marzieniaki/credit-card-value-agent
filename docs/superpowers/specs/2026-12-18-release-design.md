# Phase 8 Release — Design

**Status:** draft for approval · **Date:** 2026-12-18 · **Plan section:** [PLAN.md Phase 8](../../PLAN.md#phase-8-release)

## Intent

Put the Credit Card Value Agent online as a public demo, so it can go in Marzieh's portfolio, and explain the project to someone reviewing it. A visitor opens a link, picks a card, chats, and sees the result. A reader of the repo finds a working link, screenshots, an example conversation and a write-up.

## Goals

- The app runs at a public URL on **Render's free plan**, set up by a `render.yaml` file in the repo (Render's built-in Python runtime, no Docker). Both are Marzieh's choices.
- A **deploy checklist** (`docs/DEPLOY.md`): hosting, API key kept as a secret, spending limit on the key, logs without personal data, and a rollback plan.
- A README **Demo** section: the link, screenshots and an example conversation.
- **`docs/WRITEUP.md`**: the problem, the split between the LLM and the code, how invented features are prevented, the evaluation results, and the limitations.
- Phase 8 acceptance (PLAN.md): the checklist is complete and the app runs at a public URL; a fresh clone runs locally by following the README; every card is still current on release day.

## Non-goals

- Any change to how the agent, calculator or questions behave.
- A database or persistent storage (the free plan has no disk), user accounts, analytics, or a custom domain.
- Keeping the app awake. Pinging it so it never sleeps would go against how the free plan is meant to be used and would use up the free hours.

## Anti-goals (would make this a failure even if it works)

- A visitor can run up a large bill on Marzieh's API key.
- The API key, or any visitor's IP address or message text, appears in git or in the logs.
- The demo says or implies it gives financial advice, or shows a card whose terms are out of date.

## Constraints and facts

- **Render free web services** sleep after 15 minutes with no traffic and take about a minute to wake. They have 512 MB of memory and 0.1 CPU, run as one instance, and have no persistent disk.
- **The app keeps conversations and counters in memory** (Phase 6). Each time it sleeps and wakes, or is redeployed, the daily counters reset ($10 estimated spending, 100 conversations, 5 per visitor). So **the spending limit in the Anthropic Console is the real cap**, and setting it is a required step, not an extra.
- **Visitor IP behind Render's proxy:** `request.client.host` (`src/ccva/web/app.py:186`) would be Render's proxy, so every visitor would share one counter. The app must take the visitor's IP from the header Render's proxy sets. A visitor must not be able to fake it: if the server trusts the *leftmost* `X-Forwarded-For` entry, anyone can send their own and get unlimited checks. Use the entry Render adds itself (check against Render's docs which header and which position that is).
- **Server request logs include the client IP.** Turn them off (`--no-access-log`), or replace them with lines that have no IP. Render's own request logs (which include IPs) exist only on Pro workspaces and up, not on the free plan. DEPLOY.md says this so an upgrade doesn't quietly bring them back.
- **The app's own log lines:** the conversation line (`store.py:155`) holds a card id and counts only, and stays. The error line (`app.py:257`) also writes the error's message (`exc`), and an API error or an unexpected error can carry text, possibly part of what the visitor typed. *My call:* change it to log the error type only (plus the HTTP status for API errors), test-first.
- **Install only what runs the app:** `uv sync --frozen --no-dev` (no pytest, ruff or Playwright on the server).
- **No secrets in git** (PLAN.md global rule): `ANTHROPIC_API_KEY` is set in Render's dashboard as a secret. In `render.yaml` it is listed with `sync: false`, so the value never lives in the file.
- **Card freshness:** all 5 cards were last verified on 2026-12-11. They are "current" for 90 days (`ccva.cards.freshness`), so they are current on release day if the release is before 2027-03-11. The release checklist still includes this check.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **Fly.io**, one always-on machine (about $3.69 a month) | Counters stay correct; costs money and needs a card | Not chosen |
| **Render free** | $0; sleeps (a 1-minute first load) and counters reset on each wake | **Chosen by Marzieh** |
| **FastAPI Cloud free** | $0; turns itself off when idle and can run up to 3 copies, which breaks the in-memory counters | Not chosen |

Setup on Render:

| Approach | Trade-off | Decision |
|---|---|---|
| **`render.yaml` + Render's built-in Python runtime** | Simple; the setup is in git and readable | **Chosen by Marzieh** |
| Dockerfile | Works the same on any host; one more thing to learn, and slower builds | Not chosen |

## Design

### 1. `render.yaml` (repo root)
One free web service built from `main`:
- **Build:** `uv sync --frozen --no-dev`.
- **Start:** uvicorn on `0.0.0.0:$PORT` serving `ccva.web.app:app`, as **one process (one worker)**, with access logs off.
- **Python version:** pinned to 3.11 or newer (for example with a `.python-version` file or the `PYTHON_VERSION` setting, whichever Render's docs say the built-in runtime reads).
- **Health check:** a cheap existing endpoint (`GET /api/cards`) or a new `/healthz`. It must not call the API.
- **Environment:** `ANTHROPIC_API_KEY` with `sync: false`, plus the limit settings. My proposal (Marzieh can change it): lower `DAILY_SPEND_LIMIT_USD` to 3 for the public demo, because a reset counter can let a determined visitor spend about one day's limit per wake.
- **Deploys:** automatic on pushes to `main`, and only after CI passes, if Render's settings allow that.

### 2. The real visitor IP (code, test-first)
- A small function picks the visitor's IP from the request: the trusted proxy header when a setting such as `TRUST_PROXY_HEADER` names one, otherwise `request.client.host`. Local runs and tests behave as they do today.
- **Tests:**
  - Two visitors behind the proxy get separate counters.
  - A forged `X-Forwarded-For` entry from the visitor does not give a fresh counter.
  - With the setting off, the header is ignored.

### 3. Logs without personal data
- Access logs are turned off in the start command.
- A test (or a check of the start command in `render.yaml`) keeps it that way.
- The checklist records what each remaining log line contains: card id, counts, tokens and error type. Never message text or an IP address.

### 4. A note about the slow first load
- While the app sleeps, nothing from it reaches the browser, so a note on the page would appear only after the wait. *My call:* put the note next to the demo link in the README (and wherever Marzieh shares the link): the free demo sleeps when nobody uses it, and the first load can take about a minute. No page change.
- The exact wording goes through a UX-copy pass.

### 5. `docs/DEPLOY.md`: the checklist
These are steps Marzieh does in Render's and Anthropic's dashboards. I can't do them, and they need Marzieh's accounts. Each step has a box to tick:
1. **Before release:**
   - Delete the old leaked API key in the Anthropic Console. (The git history was searched on every branch: no `.env` file and no key were ever committed, so the history doesn't need rewriting.)
   - Create a **new key used only for the demo**, ideally in its own Console workspace.
   - Set a **monthly spending limit** on that workspace (proposal: $10–20).
2. **Render:**
   - Create an account and connect the GitHub repo.
   - Create the service from `render.yaml` (a "Blueprint").
   - Paste the key into the secret field.
3. **Check after deploy:**
   - The page loads at the public URL.
   - A real conversation reaches a result (about $0.10).
   - The logs show the conversation line with no message text and no IP address.
   - Two different networks (for example, a phone on cellular and a laptop) count as separate visitors.
4. **Release day:** every card shows "current" (re-verify first if not).
5. **Rollback:**
   - Render's dashboard can redeploy any earlier deploy with one click.
   - Or revert the commit on `main` and let it deploy again.
   - In an emergency, delete or disable the demo key in the Anthropic Console **and** clear `ANTHROPIC_API_KEY` in Render's dashboard. Only an empty setting makes the page say the demo is not available; a deleted key with the setting still filled in shows "Something went wrong on our side".
6. **Ongoing:**
   - Look at the Console usage page each week.
   - Re-verify the cards before 2027-03-11, when they stop being "current".

### 6. README Demo section
- The public link and the "first load can take a minute" note.
- **2 or 3 screenshots** (card list and chat; result table). They are taken by a script that runs the page locally on a **recorded eval conversation**, so the text is real Claude output and costs nothing. They are saved under `docs/images/`.
- **An example conversation**, shortened, taken from one recording (for example `rbc_avion_visa_infinite__light`), with a link to the full recording.
- The README status says Phase 8 is done.
- "How to run" is checked by following it in a fresh clone in a temporary folder (acceptance).

### 7. `docs/WRITEUP.md`
Written for a hiring manager or engineer reading a portfolio. About 2 pages, plain language. Sections:
- **The problem:** card value depends on your own spending, and issuers' pages show the best case.
- **The split between the LLM and the code:** the model phrases questions and explains results; code chooses the questions and does all the arithmetic, with `Decimal` and ranges.
- **How invented features are prevented:**
  - card records verified by hand;
  - value models checked by code;
  - the evaluation's numbers and features checks.
- **Evaluation:**
  - 20 live conversations, all checks passing, $1.87;
  - the questions-check bug that was found and fixed;
  - prompt-injection results.
- **Limitations:**
  - 5 cards;
  - terms go out of date;
  - in-memory counters;
  - no comparison between cards;
  - the free host sleeps;
  - points are valued at low, mid and high values.

## Left to the builder

- The exact Render keys and values in `render.yaml`, and which header holds the real client IP. Check both against Render's current docs.
- `/healthz` versus `/api/cards` for the health check.
- How the screenshot script drives the page (for example, Playwright with the replay client).
- The wording of the docs, which goes through UX-copy and documentation passes.

## Out of scope / later

Fly.io or another always-on host if the demo gets real traffic; counters stored outside memory; a custom domain.
