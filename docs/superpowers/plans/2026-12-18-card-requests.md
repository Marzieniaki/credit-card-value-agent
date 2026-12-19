# Card Requests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A visitor whose card isn't listed can request it from the page; the server files the request as an issue in a private GitHub repository (or adds a "+1" comment to an open one).

**Architecture:** A new module `src/ccva/web/requests.py` holds the bank list, the text cleaning, the input checks, the issue text and a small `GitHubIssues` client built on `httpx`. `app.py` gets two routes (`GET /api/banks`, `POST /api/card-requests`) with their own in-memory limits, reusing `DailyCounter`, `VisitorCounter` and `visitor_key`. The page gets a `<details>` form under the card list. Tests never reach GitHub: an `httpx.MockTransport` fake stands in, so the real client code (URLs, headers, body) is exercised.

**Tech Stack:** Python 3.11, FastAPI, Pydantic 2, httpx 0.29 (already installed through `fastapi[standard]`), pytest, Playwright, plain JavaScript.

**Spec:** `docs/superpowers/specs/2026-12-18-card-requests-design.md`

## Global Constraints

- CSP stays `default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'`. The browser calls only Piggy Bank's server; only the server calls GitHub.
- The GitHub key (`CARD_REQUESTS_TOKEN`) is never in git, a response, a log line, a `repr`, or the browser. `Settings` stores only whether it is present.
- No new dependency is installed. Add `"httpx>=0.28"` to `[project].dependencies` in `pyproject.toml` (it is imported directly now), then `uv lock`; `uv.lock` must not gain new packages.
- Request bodies stay under the existing `MAX_BODY_BYTES = 4096`.
- Counters live in memory, one process, Toronto day (`toronto_today`), like the chat limits.
- Tests never call GitHub.
- Requests are an add-on: if they fail or are not configured, `/api/cards` and the card check behave exactly as today.
- Exact copy from the spec: thanks message `Thanks! New cards are usually added within a week. Check back then.`; form note `We can only add Canadian credit cards.`; unavailable message `Card requests aren't available right now.`
- Docs use "they" or Marzieh's name, never gendered pronouns (grep `\b(her|she|his|he)\b` on changed docs before each commit).
- Run `uv run ruff check` and `uv run ruff format` (bare, like CI) before each commit.

## Review Focus

1. **Text that is only risky characters** (`"***"`, `"<>"`, `` "`#`" ``, spaces): after cleaning it is empty, and the visitor gets the plain "type the card's name" message, never an issue titled `"RBC Royal Bank: "`. Test: `test_card_of_only_symbols_is_empty` (Task 1).
2. **Many requests at the same moment from one visitor** (a script sending 10 in parallel): the per-visitor limit still holds at 3, because the check, the GitHub calls and the counting run under one lock. Test: `test_parallel_requests_respect_visitor_limit` (Task 3).
3. **GitHub answers 200 with something that isn't the expected JSON** (an HTML error page, a dict instead of a list): this is a GitHub failure (503, nothing counted), not a 500. Test: `test_github_bad_json_is_unavailable` (Task 3).
4. **"Other" with a bank name that matches a listed bank in a different case** (`"rbc royal bank"` typed under Other, then RBC picked from the list): the second request adds a "+1" to the first issue instead of opening a new one. Test: `test_repeat_ignores_case_and_other` (Task 3).
5. **The banks list fails to load on the page** (server down or old cached page): the request form stays hidden, and the card list and Start button still work. Test: `test_request_form_hidden_when_banks_fail` (Task 4).

---

### Task 1: Bank list, text cleaning and input checks

**Files:**
- Create: `src/ccva/web/requests.py`
- Test: `tests/web/test_w_requests.py`

**Interfaces:**
- Produces (all in `ccva.web.requests`):
  - `OTHER = "Other"`
  - `BANKS: tuple[str, ...]`: exactly, in this order: `"American Express Canada", "BMO", "Brim Financial", "Canadian Tire Bank", "Capital One Canada", "CIBC", "Desjardins", "MBNA", "National Bank", "Neo Financial", "PC Financial", "RBC Royal Bank", "Rogers Bank", "Scotiabank", "Simplii Financial", "Tangerine", "TD", "Wealthsimple", "Other"`.
  - `BANK_NAME_MAX = 60`, `CARD_NAME_MAX = 80`, `LABEL = "card-request"`
  - `REQUEST_MESSAGES: dict[str, str]` with these keys and texts:
    - `"unknown_bank"`: `"Please choose a bank from the list."`
    - `"no_bank_name"`: `"Please type the bank's name."`
    - `"no_card"`: `"Please type the card's name."`
    - `"bank_too_long"`: `"Please keep the bank name to 60 characters or fewer."`
    - `"card_too_long"`: `"Please keep the card name to 80 characters or fewer."`
    - `"visitor_limit"`: `"You've sent {n} card requests today. Please try again tomorrow."`
    - `"daily_limit"`: `"We've had a lot of card requests today. Please try again tomorrow."`
    - `"unavailable"`: `"Card requests aren't available right now."`
  - `clean_text(text: str) -> str`
  - `class CardRequestBody(BaseModel)`: `model_config = ConfigDict(extra="forbid")`; `bank: str = Field(max_length=200)`; `bank_other: str = Field(default="", max_length=200)`; `card: str = Field(max_length=200)`.
  - `@dataclass(frozen=True) class CleanRequest`: `bank: str`, `card: str`, property `title -> str` = `f"{bank}: {card}"`.
  - `class CardRequestError(Exception)`: attribute `key: str` (a `REQUEST_MESSAGES` key).
  - `parse_card_request(body: CardRequestBody) -> CleanRequest` (raises `CardRequestError`).
  - `issue_body(req: CleanRequest, today: date) -> str` and `comment_body(today: date) -> str`.

- [ ] **Step 1: Write the failing tests** in `tests/web/test_w_requests.py`:

```python
from datetime import date

import pytest

from ccva.web.requests import (
    BANKS,
    OTHER,
    CardRequestBody,
    CardRequestError,
    CleanRequest,
    clean_text,
    comment_body,
    issue_body,
    parse_card_request,
)


def test_banks_list_is_the_spec_list():
    assert len(BANKS) == 19 and BANKS[-1] == OTHER == "Other"
    assert BANKS[0] == "American Express Canada" and "Wealthsimple" in BANKS


def test_mention_is_removed():
    assert clean_text("@octocat ION+") == "at octocat ION+"
    assert "@" not in clean_text("a@b@c")


def test_markdown_link_becomes_plain_words():
    assert clean_text("[x](https://evil)") == "xhttps://evil"


def test_html_loses_brackets():
    assert clean_text("<script>alert(1)</script>") == "scriptalert1/script"


def test_whitespace_and_control_characters():
    assert clean_text("  RBC \t\n  ION+  ") == "RBC ION+"
    assert clean_text("A\x00B​C‮D") == "ABCD"  # control, zero-width, direction override


def test_real_names_survive():
    assert clean_text("Odyssée 2% $0 cash-back!") == "Odyssée 2% $0 cash-back!"


def test_every_listed_character_is_removed():
    assert clean_text("a<>[]()`*_#|~\\b") == "ab"


def test_card_of_only_symbols_is_empty():  # Review Focus 1
    for card in ("***", "<>", "   ", "`#`"):
        with pytest.raises(CardRequestError) as e:
            parse_card_request(CardRequestBody(bank="TD", card=card))
        assert e.value.key == "no_card"


def test_listed_bank_ignores_bank_other():
    req = parse_card_request(CardRequestBody(bank="TD", bank_other="junk", card=" Aeroplan "))
    assert req == CleanRequest(bank="TD", card="Aeroplan")
    assert req.title == "TD: Aeroplan"


def test_other_uses_the_cleaned_bank_name():
    req = parse_card_request(CardRequestBody(bank="Other", bank_other=" Koho @x ", card="Prepaid"))
    assert req.bank == "Koho at x"


@pytest.mark.parametrize(
    ("body", "key"),
    [
        ({"bank": "Bank of Nowhere", "card": "X"}, "unknown_bank"),
        ({"bank": "td", "card": "X"}, "unknown_bank"),  # the list is exact
        ({"bank": "Other", "card": "X"}, "no_bank_name"),
        ({"bank": "Other", "bank_other": "  ", "card": "X"}, "no_bank_name"),
        ({"bank": "Other", "bank_other": "B" * 61, "card": "X"}, "bank_too_long"),
        ({"bank": "TD", "card": ""}, "no_card"),
        ({"bank": "TD", "card": "C" * 81}, "card_too_long"),
    ],
)
def test_bad_input(body, key):
    with pytest.raises(CardRequestError) as e:
        parse_card_request(CardRequestBody(**body))
    assert e.value.key == key


def test_length_counts_after_trimming():
    req = parse_card_request(CardRequestBody(bank="TD", card="  " + "C" * 80 + "  "))
    assert len(req.card) == 80


def test_issue_body_keeps_visitor_text_in_a_code_block():
    body = issue_body(CleanRequest(bank="TD", card="www.example.com"), date(2026, 12, 18))
    assert body == (
        "Requested from the Piggy Bank site on 2026-12-18 (Toronto).\n\n"
        "```text\nBank: TD\nCard: www.example.com\n```\n"
    )


def test_comment_body():
    assert comment_body(date(2026, 12, 18)) == "+1: requested again on 2026-12-18."
```

- [ ] **Step 2: Run to see them fail**

Run: `uv run pytest tests/web/test_w_requests.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'ccva.web.requests'`

- [ ] **Step 3: Implement `src/ccva/web/requests.py`** (the parts listed in Interfaces).

`clean_text` order matters; use exactly this:

```python
REMOVE = set("<>[]()`*_#|~\\")


def clean_text(text: str) -> str:
    out = []
    for ch in text:
        if ch.isspace():
            out.append(" ")
        elif unicodedata.category(ch).startswith("C") or ch in REMOVE:
            continue
        elif ch == "@":
            out.append(" at ")
        else:
            out.append(ch)
    return " ".join("".join(out).split())
```

`parse_card_request`: bank must be `in BANKS` (exact) else `unknown_bank`. For `OTHER`: `raw = body.bank_other.strip()`; `len(raw) > BANK_NAME_MAX` gives `bank_too_long`; `clean_text(raw) == ""` gives `no_bank_name`. Same for the card with `CARD_NAME_MAX`, `card_too_long`, `no_card`. Check the length on the trimmed raw text, and emptiness on the cleaned text.

- [ ] **Step 4: Run to see them pass**

Run: `uv run pytest tests/web/test_w_requests.py -q`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add src/ccva/web/requests.py tests/web/test_w_requests.py
git commit -m "feat(requests): bank list, text cleaning and input checks for card requests"
```

---

### Task 2: GitHub client, filing a request, settings

**Files:**
- Modify: `src/ccva/web/requests.py` (add the client and `file_request`)
- Modify: `src/ccva/web/settings.py` (four fields, `card_requests_ready`)
- Modify: `pyproject.toml`, `uv.lock` (httpx listed explicitly)
- Modify: `tests/web/w_helpers.py` (add `FakeGitHub`, `GITHUB_TOKEN`)
- Test: `tests/web/test_w_github.py`, `tests/web/test_w_store.py` (settings test)

**Interfaces:**
- Consumes: `CleanRequest`, `LABEL`, `issue_body`, `comment_body` (Task 1).
- Produces:
  - `ccva.web.requests.GITHUB_API = "https://api.github.com"`
  - `class GitHubIssues`:
    - `__init__(self, repo: str, token: str, transport: httpx.BaseTransport | None = None)` builds one `httpx.Client(base_url=GITHUB_API, timeout=10, transport=transport, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})`;
    - `__repr__` returns `f"GitHubIssues(repo={self.repo!r})"` (never the key);
    - `find_open(self, title: str) -> int | None`: `GET /repos/{repo}/issues` with params `state=open`, `labels=card-request`, `per_page=100`; the number of the first item whose `title.casefold()` equals `title.casefold()`;
    - `create(self, title: str, body: str) -> None`: `POST /repos/{repo}/issues` with JSON `{"title": title, "body": body, "labels": ["card-request"]}`;
    - `comment(self, number: int, body: str) -> None`: `POST /repos/{repo}/issues/{number}/comments` with JSON `{"body": body}`;
    - every call runs `response.raise_for_status()`; a JSON answer of the wrong shape raises `ValueError`, `KeyError` or `TypeError`.
  - `GITHUB_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError)`: what callers catch as "GitHub failed".
  - `file_request(github: GitHubIssues, req: CleanRequest, today: date) -> Literal["created", "added"]`
  - `default_github_factory(settings: Settings) -> GitHubIssues`: `GitHubIssues(settings.card_requests_repo, os.environ["CARD_REQUESTS_TOKEN"].strip())`.
  - `Settings` new fields: `card_requests_repo: str = ""`, `card_requests_token_present: bool = False`, `card_requests_per_visitor: int = 3`, `card_requests_per_day: int = 50`; property `card_requests_ready -> bool` (repo set and key present). `from_env` reads `CARD_REQUESTS_REPO` (kept only if it matches `^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$` and is not `..`; otherwise `""` and one `logging.getLogger("ccva.web").warning("CARD_REQUESTS_REPO is not in owner/name form; card requests are off.")`), `CARD_REQUESTS_TOKEN` (presence only), `CARD_REQUESTS_PER_VISITOR`, `CARD_REQUESTS_PER_DAY`.
  - `tests/web/w_helpers.py`:
    - `GITHUB_TOKEN = "github_pat_TEST_SECRET_123"`;
    - `class FakeGitHub` with `issues: list[dict]` (each `{"number", "title", "body", "labels"}`), `comments: list[tuple[int, str]]`, `requests: list[httpx.Request]` (every request it received, in order; issue numbers start at 1), `fail_status: int | None = None`, `fail_error: Exception | None = None`, `bad_json: bool = False`;
    - `handle(request) -> httpx.Response` serves the three calls above (the list call returns open issues; the error body text is `"SECRET BODY"`);
    - `factory(self) -> Callable[[Settings], GitHubIssues]` returns `lambda s: GitHubIssues(s.card_requests_repo, GITHUB_TOKEN, transport=httpx.MockTransport(self.handle))`.
  - Add `FakeGitHub`, `GITHUB_TOKEN` to `__all__`.

- [ ] **Step 1: Write the failing tests** in `tests/web/test_w_github.py`:

```python
from datetime import date

import httpx
import pytest
from w_helpers import GITHUB_TOKEN, FakeGitHub

from ccva.web.requests import GITHUB_ERRORS, CleanRequest, GitHubIssues, file_request
from ccva.web.settings import Settings

TODAY = date(2026, 12, 18)
REPO = "owner/requests"


def client(fake):
    return fake.factory()(Settings(card_requests_repo=REPO, card_requests_token_present=True))


def test_new_request_creates_an_issue():
    fake = FakeGitHub()
    assert file_request(client(fake), CleanRequest("TD", "Aeroplan"), TODAY) == "created"
    issue = fake.issues[0]
    assert issue["title"] == "TD: Aeroplan" and issue["labels"] == ["card-request"]
    assert "```text\nBank: TD\nCard: Aeroplan\n```" in issue["body"]


def test_repeat_adds_a_comment():
    fake = FakeGitHub()
    gh = client(fake)
    file_request(gh, CleanRequest("TD", "Aeroplan"), TODAY)
    assert file_request(gh, CleanRequest("TD", "AEROPLAN"), TODAY) == "added"
    assert len(fake.issues) == 1
    assert fake.comments == [(1, "+1: requested again on 2026-12-18.")]


def test_calls_use_the_right_urls_and_headers():
    fake = FakeGitHub()
    file_request(client(fake), CleanRequest("TD", "Aeroplan"), TODAY)
    get, post = fake.requests
    assert str(get.url) == (
        "https://api.github.com/repos/owner/requests/issues"
        "?state=open&labels=card-request&per_page=100"
    )
    assert post.method == "POST" and post.url.path == "/repos/owner/requests/issues"
    assert get.headers["authorization"] == f"Bearer {GITHUB_TOKEN}"
    assert get.headers["accept"] == "application/vnd.github+json"
    assert get.headers["x-github-api-version"] == "2022-11-28"


@pytest.mark.parametrize(
    "setup",
    [
        {"fail_status": 500},
        {"fail_status": 401},
        {"fail_error": httpx.ConnectTimeout("t")},
        {"bad_json": True},
    ],
)
def test_failures_raise_github_errors(setup):
    fake = FakeGitHub(**setup)
    with pytest.raises(GITHUB_ERRORS):
        file_request(client(fake), CleanRequest("TD", "Aeroplan"), TODAY)


def test_repr_hides_the_key():
    assert GITHUB_TOKEN not in repr(client(FakeGitHub()))
```

And add to `tests/web/test_w_store.py`:

```python
def test_card_request_settings(caplog):
    s = Settings.from_env({})
    assert (s.card_requests_per_visitor, s.card_requests_per_day) == (3, 50)
    assert not s.card_requests_ready
    s = Settings.from_env({"CARD_REQUESTS_REPO": "me/reqs", "CARD_REQUESTS_TOKEN": "tok-x"})
    assert s.card_requests_ready and s.card_requests_repo == "me/reqs"
    assert "tok-x" not in repr(s)
    assert not Settings.from_env({"CARD_REQUESTS_REPO": "me/reqs"}).card_requests_ready
    for bad in ("me", "me/reqs/x", "https://github.com/me/reqs", "me/.."):
        s = Settings.from_env({"CARD_REQUESTS_REPO": bad, "CARD_REQUESTS_TOKEN": "t"})
        assert s.card_requests_repo == "" and not s.card_requests_ready
    assert "not in owner/name form" in caplog.text
```

- [ ] **Step 2: Run to see them fail**

Run: `uv run pytest tests/web/test_w_github.py tests/web/test_w_store.py -q`
Expected: FAIL, `ImportError` (`GITHUB_TOKEN`/`GitHubIssues` missing) and the settings test failing on `card_requests_per_visitor`.

- [ ] **Step 3: Implement** the Interfaces above. `file_request`: `n = github.find_open(req.title)`; if `n` is not None, `github.comment(n, comment_body(today))` and return `"added"`; else `github.create(req.title, issue_body(req, today))` and return `"created"`. In `pyproject.toml` add `"httpx>=0.28",` to `dependencies`, then run `uv lock`.

- [ ] **Step 4: Run to see them pass, and check the lock**

Run: `uv run pytest tests/web/test_w_github.py tests/web/test_w_store.py -q && git diff --stat uv.lock`
Expected: all passed; `uv.lock` changes only the `ccva` package's dependency list (no new `[[package]]` entries).

- [ ] **Step 5: Commit**

```bash
git add src/ccva/web/requests.py src/ccva/web/settings.py pyproject.toml uv.lock tests/web/w_helpers.py tests/web/test_w_github.py tests/web/test_w_store.py
git commit -m "feat(requests): GitHub issues client, +1 on repeats, card request settings"
```

---

### Task 3: The two routes and their limits

**Files:**
- Modify: `src/ccva/web/app.py`
- Modify: `tests/web/w_helpers.py` (`make_test_client` gains `github=None`)
- Test: `tests/web/test_w_card_requests.py`

**Interfaces:**
- Consumes: everything Task 1 and Task 2 produce.
- Produces:
  - `create_app(settings, client_factory, today_fn=toronto_today, now_fn=time.monotonic, github_factory: Callable[[Settings], GitHubIssues] = default_github_factory) -> FastAPI`. The client is built once, lazily, on the first request that needs it (like `client()`).
  - `app.state.request_daily = DailyCounter(settings.card_requests_per_day)`, `app.state.request_visitors = VisitorCounter(settings.card_requests_per_visitor)`.
  - `GET /api/banks` returns `list(BANKS)`.
  - `POST /api/card-requests` with `CardRequestBody`; replies `201 {"status": "created"|"added"}`, or `{"detail": <REQUEST_MESSAGES text>}` with 422 / 429 / 503.
  - A private helper `_visitor(request) -> str` in `create_app`, used by both `start_session` and the new route (move the existing `visitor_key(...)` call into it unchanged).
  - `make_test_client(..., github: FakeGitHub | None = None)`: when given, passes `github_factory=github.factory()`.

Route order, exactly: (1) `parse_card_request`, `CardRequestError` gives 422 with its message; (2) `not settings.card_requests_ready` gives 503 `unavailable`; (3) under one `threading.Lock` held to the end: visitor `has_room` (else 429 `visitor_limit` with `n=settings.card_requests_per_visitor`), daily `has_room` (else 429 `daily_limit`), `file_request(...)`; on `GITHUB_ERRORS` log `log.warning("card request failed: %s%s", type(exc).__name__, f" status={status}" if status else "")` (status from `exc.response.status_code` for `httpx.HTTPStatusError`) and return 503 `unavailable`; on success `try_start` both counters, `log.info("card request: %s", status)`, return 201. A body that fails Pydantic (extra field, wrong type, over 200 characters) keeps the existing generic 422 handler. The lock is a deliberate choice: it makes the limits exact under parallel requests and stops parallel duplicates; the cost is that a slow GitHub makes other requesters wait (at most two 10-second calls).

- [ ] **Step 1: Write the failing tests** in `tests/web/test_w_card_requests.py`. Fixture: `READY = Settings(api_key_present=True, card_requests_repo="owner/requests", card_requests_token_present=True)`; `post(client, **body)` sends `{"bank": "TD", "card": "Aeroplan"} | body`.

```python
def test_banks_endpoint(client):
    assert client.get("/api/banks").json() == list(BANKS)


def test_new_request_opens_an_issue(): ...  # 201 {"status": "created"}; fake.issues[0]["title"] == "TD: Aeroplan"
def test_repeat_adds_a_comment(): ...  # second post: 201 {"status": "added"}; len(fake.comments) == 1
def test_repeat_ignores_case_and_other():
    ...  # Review Focus 4: bank="Other", bank_other="rbc royal bank", card="ION+";
    # then bank="RBC Royal Bank", card="ion+" gives "added", one issue


def test_unknown_bank_is_422(): ...  # detail == "Please choose a bank from the list."
def test_other_without_name_is_422(): ...  # detail == "Please type the bank's name."
def test_extra_field_is_422(): ...  # {"email": "x"} added: 422, nothing sent to fake
def test_fourth_from_one_visitor_is_429():
    ...  # 3 x 201 (different cards), 4th: 429,
    # detail == "You've sent 3 card requests today. Please try again tomorrow."


def test_other_visitor_still_allowed(): ...  # after visitor A hits 429, a client with visitor=("5.6.7.8", 5000) gets 201
def test_fifty_first_of_the_day_is_429(): ...  # Settings(card_requests_per_day=2, per_visitor=10): 3rd is 429 daily_limit text
def test_new_day_resets_limits(): ...  # make the app with a today_fn you can change; after the 429, next day: 201
def test_not_configured_is_503_and_uses_nothing():
    ...  # Settings(api_key_present=True): 4 posts all 503 "Card requests
    # aren't available right now."; no fake.requests; counters untouched
    # (app.state.request_daily.has_room(TODAY) and visitor room for 3 more)


def test_github_failure_is_503_logs_no_secrets(caplog):
    ...  # FakeGitHub(fail_status=500): 503; caplog.text contains
    # "card request failed: HTTPStatusError status=500" and neither
    # "SECRET BODY", GITHUB_TOKEN nor "Aeroplan"; then fail_status=None and
    # 3 more posts succeed (failure used nothing)


def test_github_timeout_is_503(): ...  # fail_error=httpx.ReadTimeout("t"): 503
def test_github_bad_json_is_unavailable(): ...  # Review Focus 3: bad_json=True: 503, not 500
def test_key_never_in_any_response():
    ...  # every response body and header from all the calls above
    # (success, 422, 429, 503) lacks GITHUB_TOKEN


def test_parallel_requests_respect_visitor_limit():
    ...  # Review Focus 2: 10 threads post different cards at once from one
    # visitor (ThreadPoolExecutor over one TestClient); exactly 3 x 201, 7 x 429,
    # len(fake.issues) == 3


def test_cards_still_work_when_github_is_down(): ...  # fail_status=500: /api/cards 200 with 5 cards; POST /api/sessions 201
```

Write each `...` as a real test with the assertions in its comment.

- [ ] **Step 2: Run to see them fail**

Run: `uv run pytest tests/web/test_w_card_requests.py -q`
Expected: FAIL, 404 on `/api/banks` and `TypeError` on `make_test_client(github=...)`.

- [ ] **Step 3: Implement** the routes in `app.py` as described above, and `github=` in `make_test_client`.

- [ ] **Step 4: Run the web tests**

Run: `uv run pytest tests/web -q`
Expected: all passed (the existing API tests unchanged)

- [ ] **Step 5: Commit**

```bash
git add src/ccva/web/app.py tests/web/w_helpers.py tests/web/test_w_card_requests.py
git commit -m "feat(web): GET /api/banks and POST /api/card-requests with limits and safe failures"
```

---

### Task 4: The request form on the page

**Files:**
- Modify: `src/ccva/web/static/index.html`, `src/ccva/web/static/app.js`, `src/ccva/web/static/style.css`
- Modify: `tests/browser/conftest.py` (`page_at(model, settings=None, github=None)`)
- Test: `tests/web/test_w_page.py`, `tests/browser/test_b_page.py`

**Interfaces:**
- Consumes: `GET /api/banks`, `POST /api/card-requests` and the replies from Task 3; `FakeGitHub` from Task 2.
- Produces: element ids the tests use: `request-box` (the `<details>`), `request-form`, `request-bank`, `request-other-row`, `request-bank-other`, `request-card`, `request-error`, `request-thanks`.

Markup, inside `#cards-section` after `</form>` of `#card-form`:
- `<details id="request-box" class="request" hidden>` with `<summary>Don't see your card?</summary>`.
- `<form id="request-form">`:
  - `<label for="request-bank">Bank</label>` + `<select id="request-bank">` (filled from `/api/banks`, first option `<option value="">Choose a bank</option>`);
  - `<div id="request-other-row" hidden>` with `<label for="request-bank-other">Bank name</label>` + `<input id="request-bank-other" maxlength="60" autocomplete="off">`;
  - `<label for="request-card">Card name</label>` + `<input id="request-card" maxlength="80" autocomplete="off" placeholder="e.g. RBC ION+ Visa">`;
  - `<button type="submit" class="secondary">Request it</button>`;
  - `<p class="muted">We can only add Canadian credit cards.</p>`;
  - `<p id="request-error" class="error" role="alert" hidden></p>`.
- After the form, still inside `<details>`: `<p id="request-thanks" role="status" tabindex="-1" hidden></p>`.

Behaviour in `app.js` (`loadBanks()` called on `DOMContentLoaded`):
- Fill the select and un-hide `#request-box` only when `/api/banks` succeeds; on any failure leave it hidden and log nothing to the console.
- The select's `change` shows `#request-other-row` only for `"Other"`.
- On submit: `fetch("/api/card-requests", POST JSON {bank, bank_other, card})`; a non-OK reply shows `readError(response)` in `#request-error`; a network failure shows `GENERIC_ERROR`. The submit button is disabled while sending. On 201: hide the form, set `#request-thanks` text to the exact thanks message, show it, focus it.
- Build every node with `el()` and `textContent`; no `innerHTML`.

Style: `.request summary` looks like `button.secondary` (pill, `var(--accent)` text and border, `var(--surface)` background, `cursor: pointer`, `display: inline-block`, `margin-top: 1rem`); `.request label` `display: block; font-weight: 600; margin-top: 0.75rem`; `.request select, .request input` reuse the `.message-row input` look (border `var(--input-border)`, `border-radius: 999px`, `padding: 0.5rem 1rem`, `font: inherit`, `background: var(--surface)`, `color: var(--text)`, `width: 100%`, `max-width: 24rem`). No new colour variables, so the contrast tests stay as they are.

- [ ] **Step 1: Write the failing static test** in `tests/web/test_w_page.py`:

```python
def test_request_form_markup():
    html = (STATIC / "index.html").read_text()
    assert re.search(r'<details[^>]+id="request-box"[^>]*hidden', html)
    assert "<summary>Don't see your card?</summary>" in html
    for field in ("request-bank", "request-bank-other", "request-card"):
        assert re.search(rf'<label for="{field}">', html), field
    assert re.search(r'id="request-bank-other"[^>]+maxlength="60"', html)
    assert re.search(r'id="request-card"[^>]+maxlength="80"', html)
    assert re.search(r'id="request-error"[^>]+role="alert"', html)
    assert re.search(r'id="request-thanks"[^>]+role="status"', html)
    assert "We can only add Canadian credit cards." in html
    js = (STATIC / "app.js").read_text()
    assert "/api/banks" in js and "/api/card-requests" in js
    assert "Thanks! New cards are usually added within a week. Check back then." in js
```

And in `tests/browser/test_b_page.py` (the fixture passes `settings` and `github_factory=github.factory()` through to `create_app` when given; it adds `tests/web` to `sys.path` so `w_helpers` imports):

```python
READY = Settings(
    api_key_present=True, card_requests_repo="owner/requests", card_requests_token_present=True
)


def test_request_a_card_with_the_keyboard(page_at):
    fake = FakeGitHub()
    page, _, errors = page_at(AutoModel(AVION, "light"), settings=READY, github=fake)
    summary = page.locator("#request-box summary")
    expect(summary).to_be_visible()
    summary.focus()
    page.keyboard.press("Enter")
    page.locator("#request-bank").select_option("Other")
    expect(page.locator("#request-bank-other")).to_be_visible()
    page.locator("#request-bank-other").fill("Koho")
    page.locator("#request-card").fill("Prepaid Mastercard")
    page.locator("#request-card").press("Enter")
    thanks = page.locator("#request-thanks")
    expect(thanks).to_have_text(
        "Thanks! New cards are usually added within a week. Check back then."
    )
    expect(thanks).to_be_focused()
    assert fake.issues[0]["title"] == "Koho: Prepaid Mastercard"
    assert errors == []


def test_request_error_shows_server_words(page_at):
    page, _, _ = page_at(AutoModel(AVION, "light"))  # not configured
    page.locator("#request-box summary").click()
    page.locator("#request-bank").select_option("TD")
    page.locator("#request-card").fill("Aeroplan")
    page.locator("#request-card").press("Enter")
    expect(page.locator("#request-error")).to_have_text("Card requests aren't available right now.")


def test_request_form_hidden_when_banks_fail(page_at):  # Review Focus 5
    page, base, _ = page_at(AutoModel(AVION, "light"))
    page.route("**/api/banks", lambda route: route.abort())
    page.goto(base + "/")
    expect(page.locator(f'input[value="{AVION}"]')).to_be_visible()
    expect(page.locator("#request-box")).to_be_hidden()
```

(In the last test the console shows the aborted fetch as a network error, so it doesn't assert on `errors`.)

- [ ] **Step 2: Run to see them fail**

Run: `uv run pytest tests/web/test_w_page.py -q; CCVA_REQUIRE_BROWSER=1 uv run pytest tests/browser -q`
Expected: `test_request_form_markup` fails; the three browser tests fail (no `#request-box`, or `page_at` refusing `settings=`).

- [ ] **Step 3: Implement** the markup, script, style and fixture change above.

- [ ] **Step 4: Run to see them pass**

Run: `uv run pytest tests/web -q && CCVA_REQUIRE_BROWSER=1 uv run pytest tests/browser -q`
Expected: all passed, including the existing contrast, no-`innerHTML` and browser tests.

- [ ] **Step 5: Commit**

```bash
git add src/ccva/web/static tests/web/test_w_page.py tests/browser
git commit -m "feat(page): 'Don't see your card?' request form under the card list"
```

---

### Task 5: Setup docs, Render and the full suite

**Files:**
- Modify: `docs/DEPLOY.md`, `render.yaml`, `.env.example`, `README.md`, `docs/PLAN.md`
- Test: `tests/test_render_yaml.py`

**Interfaces:**
- Consumes: the setting names from Task 2 (`CARD_REQUESTS_REPO`, `CARD_REQUESTS_TOKEN`, `CARD_REQUESTS_PER_VISITOR`, `CARD_REQUESTS_PER_DAY`).
- Produces: nothing code uses.

- [ ] **Step 1: Write the failing test**. Add to `test_blueprint_pins_the_release_settings` in `tests/test_render_yaml.py`:

```python
    assert re.search(r"key: CARD_REQUESTS_TOKEN\s+sync: false", text)
    assert re.search(r"key: CARD_REQUESTS_REPO\s+sync: false", text)
    assert "github_pat" not in text
```

`CARD_REQUESTS_REPO` is `sync: false` too (set in Render's dashboard), so the private repository's name isn't in the public repository. This is a small change from the spec, which listed it without saying how it is set.

- [ ] **Step 2: Run to see it fail**

Run: `uv run pytest tests/test_render_yaml.py -q`
Expected: FAIL on the `CARD_REQUESTS_TOKEN` assertion.

- [ ] **Step 3: Write the docs**
  - `render.yaml`: the two `envVars` entries with comments (`# private requests repo, owner/name; see DEPLOY.md "Card requests"` and `# fine-grained token: that repo only, Issues read/write`).
  - `.env.example`: a commented block `# Optional card requests (see docs/DEPLOY.md):`, then `# CARD_REQUESTS_REPO=owner/name`, `# CARD_REQUESTS_TOKEN=`, `# CARD_REQUESTS_PER_VISITOR=3`, `# CARD_REQUESTS_PER_DAY=50`.
  - `docs/DEPLOY.md`: a new section `## Card requests (optional)` before `## Ongoing`, with the spec's five steps:
    1. a private repository (for example `piggy-bank-requests`) with a `card-request` label;
    2. a fine-grained token for that repository only, with Issues: Read and write and an expiry date, plus a calendar reminder to renew it;
    3. `CARD_REQUESTS_TOKEN` and `CARD_REQUESTS_REPO` in Render's Environment page;
    4. one real request on the live site, checking that it appears in the Issues tab, then closing it;
    5. a weekly reminder to read the Issues tab, since no emails come.

    Add two short lines after the steps: deleting the token in Render switches requests off at once; and the "Include your own updates" email setting is the way to get emails later.
  - `README.md`:
    - settings-table rows: `CARD_REQUESTS_PER_VISITOR | 3 | card requests a day from one IP address` and `CARD_REQUESTS_PER_DAY | 50 | card requests a day in total`, plus a sentence under the table that requests need `CARD_REQUESTS_REPO` and `CARD_REQUESTS_TOKEN` (see DEPLOY.md) and are off without them;
    - one line in "How it works": "If your card isn't listed, you can request it; requests go to a private GitHub repository and new cards are usually added within a week.";
    - update the status line.
  - `docs/PLAN.md`: a short "After Phase 7: card requests" As-built note next to the Piggy Bank one (what was added, the private repository, no emails, the lock choice).

- [ ] **Step 4: Run the checks and the full suite**

Run: `uv run pytest tests/test_render_yaml.py -q && grep -nE '\b(her|she|his|he)\b' docs/DEPLOY.md README.md docs/PLAN.md .env.example; uv run ruff check && uv run ruff format --check && CCVA_REQUIRE_BROWSER=1 uv run pytest -q > "${TMPDIR:-/tmp}/ccva-full.txt" 2>&1; tail -3 "${TMPDIR:-/tmp}/ccva-full.txt"`
Expected: the render test passes; grep prints no new lines from this change; ruff is clean; the full suite passes (660 before this plan, plus the new tests), with no skips for the browser tests.

- [ ] **Step 5: Commit**

```bash
git add docs/DEPLOY.md render.yaml .env.example README.md docs/PLAN.md tests/test_render_yaml.py
git commit -m "docs: card requests setup (private repo, fine-grained token, Render) and settings"
```
