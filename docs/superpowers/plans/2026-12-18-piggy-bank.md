# Piggy Bank Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rename the agent Piggy Bank, give it a fixed intro, ask 5 to 10 questions, end with a short code-built "why" summary, show the working on every table row, and restyle the page (A's layout, C's colours).

**Architecture:**
- **Questions:** the stopping rule in `ccva.questions.decide` gets a minimum of 5.
- **Working:** the calculator adds a `working` string to every breakdown line. A new `ccva.agent.summary` groups the lines into the summary, which goes into the result JSON and the `calculate` tool result.
- **Name and intro:** the prompt carries the name, the off-topic rule and "repeat the summary". The fixed intro is a constant the page and the terminal chat show.
- **Evaluation:** the checks learn the new limits and the summary figures. A paid live run (approved first) re-records the 20 conversations.

**Tech Stack:** Python 3.11+, Decimal, FastAPI, plain HTML/CSS/JS, pytest, Playwright.

**Spec:** [docs/superpowers/specs/2026-12-18-piggy-bank-design.md](../specs/2026-12-18-piggy-bank-design.md)

## Global Constraints

- The LLM does no arithmetic. Every figure in the summary and in each working string is computed in Python with `Decimal`, `Fraction` or `int`.
- Money text: cents only when there are any (`$120`, `$263.47`, `$0.50`, `$1,234`). The minus sign is `−` (U+2212), as the page already uses.
- Questions: `MIN_QUESTIONS = 5`, `MAX_QUESTIONS = 10`. Below 5 only when no unanswered question is left.
- The intro text, exactly:
  > Hi, I'm Piggy Bank, a tool that checks whether one credit card is worth its fee for you. I'm not a general chat: I'll ask you 5 to 10 quick questions about your spending, then show you the numbers.
- The summary is for year 2 onward. Year 1's bonus and intro offers go in `year1_note`. Lines that are $0 are left out.
- Colours: page `#fbf8f1`, header `#f2e6cc` with a dashed `#c9b99a` bottom line, Piggy Bank bubble `#fffdf7` with a `#e3d8c0` border, your bubble `#6b5427` with white text, summary card `#fffdf7` with a 2px `#d8cbb0` border, gain `#1f6b3a`, cost `#a4161a`. Text contrast is at least 4.5:1. Box and button outlines are at least 3:1.
- No new dependencies. Plain HTML/CSS/JS. Existing ids, roles, focus handling and table headers stay.
- No user text in the system prompt. The API key is never sent to the browser.
- Paid live runs need Marzieh's approval each time. Merging to `main` deploys, so no merge without approval.
- Docs: use "they" or Marzieh's name, never "her/she". Grep before committing.

## Review Focus

1. **Several "don't know" answers leave fewer than 5 questions.** The interview ends with a verdict or "depends", never loops or crashes, and `asked` stays at 10 or less. Tested in Task 1.
2. **A total of exactly $0** (Avion light, year 2: $120 rewards, $120 fee) reads "You break even", never "−$0" or "come out ahead $0". Tested in Task 3.
3. **Money text edge cases:** `0`, `0.5`, `-120`, `1234`, `263.47`, `-0.00`. Tested in Task 2.
4. **The written sum adds up for every persona.** For all 20 runs, the summary's line amounts sum to its total, and the total equals the table's "Year 2 and later" total. Tested in Task 3.
5. **The new colours keep contrast.** Every text and outline pair in `style.css` passes 4.5:1 or 3:1, checked by a test that reads the CSS, so a later colour tweak can't quietly break it. Tested in Task 5.

---

### Task 1: Ask 5 to 10 questions

**Files:**
- Modify: `src/ccva/questions/decide.py`, `src/ccva/questions/__init__.py` (export `MIN_QUESTIONS`), `src/ccva/eval/checks.py` (questions check)
- Test: `tests/questions/test_q_decide.py`, `tests/eval/test_e_checks.py`, `tests/eval/test_e_personas.py`

**Interfaces:**
- Produces: `MIN_QUESTIONS = 5`, `MAX_QUESTIONS = 10` in `ccva.questions`. `decide(...)` keeps its signature.

- [ ] **Step 1: Write the failing tests:**

```python
def test_a_certain_verdict_still_asks_five():
    # RBC Cash Back heavy is certain after 3 answers today (8 questions exist)
    s = expected_session("rbc_cash_back_mastercard", "heavy", TODAY)
    assert s.asked == 5 and s.finished


def test_every_persona_asks_between_five_and_ten():
    # Wealthsimple has only 5 questions, so it may stop sooner once all are used
    for card_id, persona in RUNS:
        s = expected_session(card_id, persona, TODAY)
        assert s.asked <= 10, (card_id, persona, s.asked)
        assert s.asked >= 5 or not unanswered(s), (card_id, persona, s.asked)


def test_dont_know_answers_can_end_below_five():
    # answer "unknown" to every question: the interview still ends, with at most 10 asked
    ...


def test_questions_check_flags_fewer_than_five_when_more_were_possible(): ...
```

  `unanswered(s)` is a test helper: the drivers in `s.model.drivers` that are in neither `s.answers.known` nor `s.answers.dont_know`.

  `test_dont_know…`: drive a `Session` for Wealthsimple with `record_answer(s.pending, "unknown")` until `finished`. Assert `finished` and `asked <= 10`.
  
  The questions-check test: a fake conversation that ends after 3 questions while unanswered drivers remain gets a `questions` failure, and one that asked 11 gets one too.
- [ ] **Step 2: Run** `uv run pytest -q tests/questions tests/eval/test_e_checks.py tests/eval/test_e_personas.py`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** in `decide`:
  - When the verdict is certain and `asked < MIN_QUESTIONS`, keep asking.
  - Choose the question with `choose_driver` among drivers with a swing above 0. If there are none, take the first unanswered driver (not in `answers.known` or `answers.dont_know`) in `model.drivers` order.
  - Return the verdict once `asked >= MIN_QUESTIONS`, or when no unanswered driver is left.
  - At `MAX_QUESTIONS`, stop with the current verdict, or "depends" if there is none.
  - Update the questions check to "too few" (below 5 while an unanswered driver remains) and "too many" (above 10).
  - Update existing tests whose expected counts or results change. List each changed expectation in the ledger as a Ruling with the old and new value.
- [ ] **Step 4: Run** `uv run pytest -q tests/questions tests/agent tests/eval -m "not slow"`, then the whole suite. Expected: all pass, except `tests/eval/test_e_replay.py`, which now reports recordings out of date. That is expected until Task 6; skip nothing, and note it in the ledger.
- [ ] **Step 5: Commit** `feat(questions): ask at least 5 and at most 10 questions`.

### Task 2: The working on every table row

**Files:**
- Create: `src/ccva/money_text.py`
- Modify: `src/ccva/calculator/models.py` (`BreakdownLine.working: str = ""`), `earn.py` (`EarnLine.working`), `calculate.py`, `costs.py`, `offers.py`
- Test: `tests/calculator/test_calc_working.py`, `tests/test_money_text.py`

**Interfaces:**
- Produces:
  - `money_text(amount: Decimal) -> str`;
  - `BreakdownLine.working: str` (empty when there is nothing to show).

- [ ] **Step 1: Write the failing tests:**

```python
@pytest.mark.parametrize(
    "amount, text",
    [
        ("0", "$0"),
        ("0.5", "$0.50"),
        ("120.00", "$120"),
        ("263.47", "$263.47"),
        ("1234", "$1,234"),
        ("-120", "−$120"),
        ("-0.00", "$0"),
    ],
)
def test_money_text(amount, text):
    assert money_text(Decimal(amount)) == text


def test_cash_back_working():
    # RBC Cash Back Mastercard: grocery 2%, no cap
    line = line_for("rbc_cash_back_mastercard", {"grocery": 500}, key="grocery")
    assert line.working == "$500 a month × 12 × 2% = $120"


def test_points_working():
    # RBC Avion: everything else 1 point per $1
    line = line_for("rbc_avion_visa_infinite", {"everything_else": 1000}, key="everything_else")
    assert line.working == "$1,000 a month × 12 × 1 point per $1 = 12,000 points"


def test_capped_working_names_the_cap():
    # pick a capped rule from the data; the working says where the rate drops
    ...


def test_fee_and_foreign_fee_working(): ...  # fee: "$120 a year"; foreign: "2.5% × $1,200 of foreign spending = $30"
```

  `line_for` is a test helper. It builds a `SpendingProfile` with the given monthly spend (others 0) and returns the breakdown line with that key from `calculate(card, profile, TODAY)`. For the capped test, find a capped rule (`rule.cap is not None`) in `data/cards`. Assert that `working` contains the cap amount and "then".
- [ ] **Step 2: Run** the two test files. Expected: FAIL (no `money_text`, no `working`).
- [ ] **Step 3: Implement:**
  - `money_text`.
  - `EarnLine.working`, built in `annual_earn` from the rule's monthly spend, rate and cap. Shared caps say "shared cap of $X, then Y".
  - `calculate` copies it to `BreakdownLine.working`.
  - Fee, foreign-fee and perk lines fill `working` where they're computed (perks: the stated value). Bonus and intro lines keep their `note` and leave `working` empty.
  - Rates use `Decimal` formatting without trailing zeros (`2%`, `0.5%`, `1.5 points per $1`).
- [ ] **Step 4: Run** `uv run pytest -q tests/calculator tests/test_money_text.py tests/agent`. Expected: PASS. The fingerprint changes because results change; that is fine.
- [ ] **Step 5: Commit** `feat(calculator): show the working on every breakdown line`.

### Task 3: The "why" summary

**Files:**
- Create: `src/ccva/agent/summary.py`
- Modify: `src/ccva/agent/result.py` (add `"summary"`), `src/ccva/agent/tools.py` (if the calculate tool result is built separately from `build_result`, include it there too)
- Test: `tests/agent/test_a_summary.py`

**Interfaces:**
- Consumes: `money_text`, `BreakdownLine.working` (Task 2).
- Produces: `build_summary(result: dict) -> dict` with keys:
  - `title: str`
  - `lines: list[{"label", "amount", "working"}]`, where `amount` is a Decimal string with a sign, year 2 mid
  - `total: str`
  - `total_label: str`
  - `sum_text: str`
  - `year1_note: str`

  `build_result(...)["summary"]` is that dict.

- [ ] **Step 1: Write the failing tests:**

```python
def test_avion_light_breaks_even():
    s = summary_for(
        "rbc_avion_visa_infinite", "light"
    )  # year 2: rewards 120, fee −120 (checked 2026-12-18)
    assert s["title"] == "Why it isn't worth it for you"
    assert [(l["label"], l["amount"]) for l in s["lines"]] == [
        ("Card fee", "-120.00"),
        ("Rewards on your spending", "120.00"),
    ]
    assert s["total_label"] == "You break even" and s["total"] == "0.00"
    assert s["sum_text"] == "120 − 120 = 0"
    assert "$550" in s["year1_note"]  # year 1: two welcome bonus parts


def test_rewards_line_working_for_points():
    s = summary_for("rbc_avion_visa_infinite", "light")
    rewards = s["lines"][1]
    assert "points valued at about 1¢ each" in rewards["working"]


def test_every_persona_adds_up():
    for card_id, persona in RUNS:
        result = expected_result(card_id, persona, TODAY)
        s = result["summary"]
        assert sum(Decimal(l["amount"]) for l in s["lines"]) == Decimal(s["total"])
        assert Decimal(s["total"]) == Decimal(result["breakdown"]["year2_plus"]["mid"])
        assert all(Decimal(l["amount"]) != 0 for l in s["lines"])


def test_titles_follow_the_verdict():
    ...  # worth_it → "Why it's worth it for you", total_label "You come out ahead";
    # worth_it_if_paid_in_full → "Worth it only if you pay in full each month";
    # depends → title starts "It's close"; a negative total → "You'd lose"
```

  `summary_for` uses `expected_result(card_id, persona, TODAY)["summary"]`. Check the Avion light figures against `expected_result` before fixing the literals. If they differ, the test literals follow the calculator and the change is ledgered.
- [ ] **Step 2: Run** `uv run pytest -q tests/agent/test_a_summary.py`. Expected: FAIL (no module).
- [ ] **Step 3: Implement `build_summary`:**
  - Group the `year2_plus.mid` amounts by kind, in this order:
    - Card fee: `fee`;
    - Interest: `interest`, only with a balance;
    - Rewards on your spending: `earn`;
    - Perks you said you'd use: `perk`;
    - Foreign transaction fees: `fx_fee`.
  - Leave out groups that come to $0.
  - The rewards working: "on {money_text(total monthly spend)} a month across N categories (each one in the table below)", plus "points valued at about {mid}¢ each" for points cards.
  - `sum_text` joins the absolute amounts with `+`/`−` in line order, then `=` and the total, using `money_text` without the `$`.
  - `year1_note` sums the `bonus` and `intro` lines' `year1.mid`: "In year 1 you also get the $X welcome bonus" (or "intro offer"). It is empty if that sum is 0.
- [ ] **Step 4: Run** `uv run pytest -q tests/agent tests/web`. Expected: PASS. Web result JSON tests may need `summary` added to their expected keys.
- [ ] **Step 5: Commit** `feat(agent): code-built "why" summary in the result`.

### Task 4: Name, intro and prompt

**Files:**
- Modify: `src/ccva/agent/prompt.py` (`AGENT_NAME = "Piggy Bank"`, `INTRO`, prompt rules), `src/ccva/agent/__init__.py` (export `INTRO`), `src/ccva/web/app.py` (start response gains `"intro": INTRO`), `scripts/chat.py`
- Test: `tests/agent/test_a_prompt.py` (new), `tests/web/test_w_api.py`, `tests/agent/test_a_chat.py`

**Interfaces:**
- Produces:
  - `INTRO: str`, the exact text in Global Constraints;
  - the `POST /api/sessions` JSON gains `"intro"`.

- [ ] **Step 1: Write the failing tests:**
  - `INTRO` equals the exact text.
  - `"Piggy Bank" in SYSTEM_PROMPT`.
  - The prompt says to show the summary lines exactly as given.
  - The prompt has the off-topic rule (it contains "only here for the numbers").
  - The start response has `intro == INTRO`.
  - `scripts/chat.py` prints `INTRO` before the first prompt and labels replies "Piggy Bank:".
  - `INTRO` is never in `session.messages`, so it is never sent to Claude.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** Prompt additions, kept short in the prompt's own style:
  - Your name is Piggy Bank.
  - If the person writes about anything else, say in one sentence that you are only here for the numbers, then repeat the current question.
  - In the result, after any warnings, give the verdict, then show the `summary` lines, `sum_text` and `year1_note` exactly as given, then break-even, assumptions, verified date and the disclaimer.
- [ ] **Step 4: Run** `uv run pytest -q tests/agent tests/web`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: the agent is Piggy Bank, with a fixed intro`.

### Task 5: The new look

**Files:**
- Modify: `src/ccva/web/static/index.html`, `app.js`, `style.css`
- Test: `tests/web/test_w_contrast.py` (new), `tests/browser/test_b_page.py`, `tests/web/test_w_page.py`

**Interfaces:**
- Consumes: `intro` from the start response (Task 4), `result.summary` (Task 3).

- [ ] **Step 1: Write the failing tests:**
  - **`test_w_contrast.py`:** parse the `--name: #hex;` variables in `style.css` and assert these pairs:
    - text on page and on the Piggy Bank bubble: at least 4.5;
    - white on the user bubble: at least 4.5;
    - gain and cost on the summary card: at least 4.5;
    - the input border on its background: at least 3.

    Use the WCAG relative-luminance formula, written in the test.
  - **Browser:**
    - the header and title read "Piggy Bank";
    - the first bubble after Start is the intro, labelled "Piggy Bank";
    - the result section starts with the summary card: heading "Why it isn't worth it for you" for the replayed Avion light, with lines and the sum;
    - each table row shows its working.
  - **Page test:** `index.html` title is "Piggy Bank".
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement:**
  - CSS variables and rules per Global Constraints, with the answer-box border set to the darkest `#9c8457`-like brown that passes 3:1. Measure it in the test.
  - Header with a pig mark `<span aria-hidden="true">🐷</span>`.
  - The intro bubble rendered from `body.intro` before `sendMessage(body.opening)`.
  - The summary card built with DOM methods (no `innerHTML` of server text, as today). Gain and cost colours come with a sign character, not colour alone.
  - The working shown under each table row's label.
  - Use the frontend-ui-engineering and accessibility-review skills on the result.
- [ ] **Step 4: Run** `CCVA_REQUIRE_BROWSER=1 uv run pytest -q tests/web tests/browser`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): Piggy Bank look, intro bubble and summary card`.

### Task 6: Evaluation, the paid re-record, screenshots and docs

**Files:**
- Modify: `src/ccva/eval/checks.py` (summary figures), `tests/eval/e_helpers.py` (`_honest_result` includes the summary lines), `eval/recordings/*`, `eval/reports/`, `docs/images/*`, `README.md`, `docs/PLAN.md`
- Test: `tests/eval/test_e_checks.py`

- [ ] **Step 1: Write the failing test** `test_figures_require_the_summary_lines`. An honest reply passes. A reply missing the rewards line's amount, or with the total's sign flipped, fails `figures`.
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement.** `_misstated` also requires each summary line's amount (with its sign) and the total in the result reply. The fake model's honest reply includes them.
- [ ] **Step 4: Run** the whole suite. Expected: everything passes except the 20 replay tests, which say "recording out of date". Commit `feat(eval): check the summary figures and the 5-10 question limits`.
- [ ] **Step 5: Stop and ask Marzieh** to approve the paid live run (20 conversations, about $2). Only after approval, run `caffeinate -i uv run --env-file .env python scripts/eval.py --live` in the background and read the report:
  - a check bug: fix it test-first and replay;
  - a real fault: list it in `eval/known_failures.json` with the reason and date;
  - never re-run for luck.
- [ ] **Step 6: Retake the screenshots** (`scripts/screenshots.py`). Open each one to check it, then update:
  - the README: name, status, the example conversation from the new Avion light recording, the questions limits in the Evaluation section;
  - PLAN.md "As built".
- [ ] **Step 7: Run** the whole suite with `CCVA_REQUIRE_BROWSER=1`, then bare ruff. Commit `eval: re-record for Piggy Bank; screenshots and docs`.
