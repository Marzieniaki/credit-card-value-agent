# Card requests: design

**Date:** 2026-12-18
**Status:** draft, waiting for Marzieh's approval (builder check done)

## Why

Piggy Bank knows 5 Canadian cards. A visitor whose card isn't listed today just leaves. Marzieh wants those visitors to be able to ask for their card, so that:

- the visitor gets a clear next step ("usually within a week") instead of a dead end;
- Marzieh learns which cards people actually want, and adds them by hand, the same way the current 5 were entered.

## Goals

1. Under the card list, a visitor can request a card: a bank picked from a list of Canadian issuers (or "Other", with a typed bank name) and a typed card name.
2. Each request ends up as an issue in a **separate private GitHub repository** that only Marzieh can see (Marzieh chose this, 2026-12-18).
   - **No emails** (Marzieh chose this, 2026-12-18). The key belongs to Marzieh's account, so requests are posted as Marzieh, and GitHub doesn't email people about their own activity.
   - Marzieh checks the repository's Issues tab about once a week, which matches the "usually within a week" promise.
   - If emails are ever wanted, GitHub's "Include your own updates" email setting turns them on, with no code change.
3. A repeat request for a card that already has an open issue adds a "+1" comment to that issue instead of a new issue, so the issues list shows demand.
4. The page then says: "Thanks! New cards are usually added within a week. Check back then." The form always says "We can only add Canadian credit cards."

## Non-goals

- No contact details. No email or name is asked for or stored. The visitor checks back.
- No automatic card adding. Marzieh still enters each card from the issuer's public terms.
- No request form in the terminal chat. The chat is a developer tool and takes a card id.
- No checking whether a card really exists or is Canadian. The bank list and the note set expectations; Marzieh decides when reading the issue.
- No admin page. GitHub's Issues tab is the admin page.

## Anti-goals (a failure even if it works)

- A visitor's free text appears anywhere public, including the public project repository.
- The GitHub key reaches the browser, a log line or git.
- A request can ping people or post working links on GitHub (an @-mention or a link inside the card name).
- A GitHub outage, or a missing key, breaks the card check itself. Requests are an add-on: if they fail, everything else keeps working.
- Spam can fill Marzieh's inbox without limit.

## Constraints

- **Security rules stay as they are.** The browser talks only to Piggy Bank's own server (CSP `connect-src 'self'`); the server calls GitHub. No new script or style sources.
- **Secrets:** the key lives only in Render's secret field and in Marzieh's local `.env`, never in git, never printed. PLAN rule: "No secrets in git."
- **No new dependency to install.** Use `httpx`, already installed through `fastapi[standard]`. Add it to `pyproject.toml` explicitly, because the code now imports it directly.
- **One process, in-memory counters**, like the existing chat limits (Render free plan). Counters reset when the app restarts or wakes.
- **Request bodies stay under the existing 4 KB limit.**
- **Tests never call GitHub.** A fake GitHub client stands in, the same way a fake Claude does today.
- **Docs:** "they" or Marzieh's name, never gendered pronouns.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **The server calls GitHub's issues API** (key in Render) | Free; GitHub sends the emails and keeps the list; needs a one-time key setup | **Chosen**: the only option that keeps requests after a restart without a new service |
| Save requests to a file on the server | No setup | Rejected: Render's free plan wipes files on every restart and deploy |
| Send an email per request | Familiar | Rejected: needs a new email account and sending service, and a second secret |

Where the issues go:

| Option | Trade-off | Decision |
|---|---|---|
| The public project repository | No setup | Rejected: visitors' free text and spam would be public on the portfolio project |
| **A separate private repository** | One minute of setup | **Chosen by Marzieh**: only Marzieh sees requests; a leaked key can only touch that one private repository |

## How it works

### Page (`src/ccva/web/static/*`)

Under the card list, a button-styled link **"Don't see your card?"** opens a small form in place (a `<details>` element or a button toggling a hidden section, keyboard and screen-reader friendly):

```
 Don't see your card?
 ┌──────────────────────────────────────────────┐
 │ Bank         [ RBC Royal Bank          ▾ ]   │
 │              (Other → "Bank name" box)       │
 │ Card name    [ e.g. RBC ION+ Visa         ]  │
 │                                [ Request it ]│
 │ We can only add Canadian credit cards.       │
 └──────────────────────────────────────────────┘
 ✓ Thanks! New cards are usually added within a week. Check back then.
```

- Fields: a `<select>` of banks, a "Bank name" text box shown only for "Other", and "Card name" (`maxlength` 80; bank name 60). Every field has a visible `<label>`.
- On success, the form is replaced by the thanks message in a `role="status"` region, and focus moves to it.
- Errors show in the form's own `role="alert"` paragraph, worded by the server: an empty field, the daily limits, or "Card requests aren't available right now."
- The look reuses the Piggy Bank styles (pill buttons, the warm colours). No new colours unless the contrast tests cover them.

**The bank list** (the server's list is the source of truth; the page loads it from `GET /api/banks`, so the two can't drift):
American Express Canada, BMO, Brim Financial, Canadian Tire Bank, Capital One Canada, CIBC, Desjardins, MBNA, National Bank, Neo Financial, PC Financial, RBC Royal Bank, Rogers Bank, Scotiabank, Simplii Financial, Tangerine, TD, Wealthsimple, Other.

### Server (`src/ccva/web/requests.py`, new; routes in `app.py`)

- **`GET /api/banks`**: the bank list above, as JSON.
- **`POST /api/card-requests`**: body `{"bank": "...", "bank_other": "...", "card": "..."}` (extra fields refused, as elsewhere).
  1. **Check the input.**
     - `bank` must be in the list.
     - `bank_other` is required only for "Other" (1–60 characters after trimming) and ignored otherwise.
     - `card` is 1–80 characters after trimming.
     - Anything else gets a 422 with a plain message.
  2. **Clean the text** (`clean_text`). It *removes* risky characters and keeps everything else, so real names with accents ("Odyssée"), `%`, `$` or `!` survive:
     - collapse whitespace and remove control characters;
     - replace `@` with " at ", so nothing mentions anyone;
     - remove `<`, `>`, `[`, `]`, `(`, `)`, `` ` ``, `*`, `_`, `#`, `|`, `~` and `\`, so no Markdown or HTML survives.

     Links are stopped by the issue layout, not by the cleaning (see "GitHub"): the visitor's text only ever appears inside a code block, where GitHub never makes links, and the cleaning removes backticks, so the text can't break out of it. *(My call, after the builder check: GitHub turns `www.example.com` into a link even without `https://`.)*
  3. **Check the limits.** 3 requests a day per visitor (same visitor key and `TRUSTED_PROXY_HOPS` logic as the chat), and 50 a day in total (Toronto day, as for the chat). Over a limit gets a 429 with its own message.
  4. **Not configured** (no key or no repository set) gets a 503: "Card requests aren't available right now." This is checked before the limits, so it uses none of the visitor's 3.
  5. **File the request**: see "GitHub" below. On success, return 201 with `{"status": "created" | "added"}`. Only a successful request counts toward the limits.
  6. **On a GitHub failure** (timeout, network error, any non-2xx answer): 503 with the same "aren't available" message. The log line gives only the error type and HTTP status, never the response body or the key (the same rule as the Claude errors).

### GitHub (`GitHubIssues` client in `requests.py`)

- **Settings:**
  - `CARD_REQUESTS_REPO`, as `owner/name`. Its format is checked at start-up; a bad value disables requests and logs one warning.
  - `CARD_REQUESTS_TOKEN`, the key. `Settings` keeps only whether it is present, like `api_key_present`; the client reads the key from the environment when it is built.
- **Calls** (GitHub REST API, `https://api.github.com`, headers `Authorization: Bearer <key>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, a 10-second timeout):
  - **Find an open request:** `GET /repos/{repo}/issues?state=open&labels=card-request&per_page=100`. Compare titles exactly, ignoring case.
  - **New request:** `POST /repos/{repo}/issues` with:
    - title `"<Bank>: <Card>"` (cleaned);
    - label `card-request`;
    - a short body: "Requested from the Piggy Bank site on <date> (Toronto).", then the bank and the card inside a fenced code block (```), so nothing in them becomes a link or formatting.
  - **Repeat request:** `POST /repos/{repo}/issues/{number}/comments` with "+1: requested again on <date>."
- **Limits are soft across restarts** *(my call, after the builder check)*: the counters live in memory, like the chat limits, and reset when the free server sleeps (after 15 idle minutes) or restarts. Someone with many addresses could send more than 50 in a day. Accepted for now: the 3-per-visitor limit still holds, and a hard cap would need an extra GitHub call per request. If spam ever shows up, Marzieh can delete the key in Render to switch requests off at once.
- **Duplicates:** two identical requests arriving at the same moment may create two issues. That's acceptable; Marzieh can close one.
- **The key:** a **fine-grained personal access token** that can reach only the private requests repository, with the single permission **Issues: Read and write**. With it, even a leaked key can only read and write issues in that one private repository.

### Docs

- **`docs/DEPLOY.md`**, a new section "Card requests (optional)" with Marzieh's one-time steps:
  1. Create a private repository (for example `piggy-bank-requests`), with a `card-request` label.
  2. Create a fine-grained token: that repository only, Issues read and write, with an expiry date (and a calendar reminder to renew it).
  3. Add `CARD_REQUESTS_TOKEN` (secret) and `CARD_REQUESTS_REPO` in Render.
  4. Check it with one real request on the live site: the issue appears in the private repository's Issues tab. Then close that test issue.
  5. Add a weekly reminder to look at the Issues tab (no emails come).
- **`render.yaml`:** `CARD_REQUESTS_TOKEN` with `sync: false`, and `CARD_REQUESTS_REPO`.
- **`.env.example`:** both variables, commented out.
- **README:** a settings-table row for each limit, and one line in "How it works".

## Testing

- **Unit tests for `clean_text`:**
  - `@user` loses its mention;
  - `[x](https://evil)` becomes plain words;
  - `<script>` loses its brackets;
  - long whitespace collapses;
  - an empty result after cleaning counts as empty.
- **API tests with a fake GitHub:**
  - a new request opens an issue with the right title, label and body;
  - a repeat adds a comment;
  - an unknown bank gets 422; "Other" without a bank name gets 422;
  - the 4th request from one visitor gets 429; the 51st of the day gets 429;
  - not configured gets 503 and uses up nothing;
  - a GitHub failure gets 503, its log line has no body or key, and nothing is used up;
  - the key never appears in any response.
- **A browser test (Playwright, fake GitHub):** open the form with the keyboard, pick "Other", fill both boxes, send, and see the thanks message get focus.
- **Static page tests:** labels on every field; no `innerHTML`; any new colours are added to the contrast tests.

## Left to the builder

- Exact wording of the error messages (short, plain; use the UX-copy skill).
- Whether the toggle is a `<details>` element or a button with a hidden section, whichever tests well with the keyboard and screen readers.
- Where the request counters live (next to the chat counters, or a small class of their own).
- The fake GitHub's shape, matching how the fake Claude is built in tests.
