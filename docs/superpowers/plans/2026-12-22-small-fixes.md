# Small Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the six minor issues deferred by the ask-everything review, without changing any calculated amount.

**Architecture:** Result notes (`agent/result.py`), one session error (`agent/session.py`), a dead parameter (`questions/decide.py`), one settings default plus docs, and the welcome question text in the five value models. The data change re-records the eval in one paid live run at the end.

**Tech Stack:** Python 3.11, uv, Pydantic 2, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-22-small-fixes-design.md`

## Global Constraints

- Test first for every fix: watch it fail, then pass. Full suite green with `CCVA_REQUIRE_BROWSER=1`; it takes 11–17 min, so run it in the background. Never mix `tests/calculator` with other folders in one pytest call.
- No calculated amount changes; the calculator is not touched.
- The live site keeps `render.yaml`'s `DAILY_SPEND_LIMIT_USD: "3"`.
- The paid live eval runs only with Marzieh's approval at the time (about $3.20).
- Public terms only; no secrets; no gendered pronouns in docs (grep before commit); `uv run ruff check` and `uv run ruff format` before push; README status updated before the PR.

## Review Focus

1. Foreign spending answered "not sure" twice on the Avion: it is folded in at its typical $100, and the everyday note must say $100, not nothing.
2. Wealthsimple has its own foreign-currency earn rule: its everyday note must not get the extra sentence.
3. A balance answered with a rough range keeps its "You said roughly …" note; only the twice-unsure balance note changes.
4. During an open follow-up, Claude recording the same question with a bad value still gets the existing answer-form error; only a different question gets the new follow-up error.
5. All five new welcome questions pass the validator (end with "?", at most 200 characters, name the card).

Each line has its test in the owning task.

---

### Task 1: Result notes (#1 foreign folded into everyday, #4 balance unsure)

**Files:**
- Modify: `src/ccva/agent/result.py` (`_unsure_note`, `fill_ins`)
- Test: `tests/agent/test_a_result.py`

**Interfaces:**
- Consumes: `answered_session(card_id, overrides)` from `tests/agent/a_helpers.py`.
- Produces: none used by later tasks.

- [ ] **Step 1: Write the failing tests**

```python
EVERYDAY = "spend:everything_else"
FOREIGN = "spend:foreign_currency"


def test_everyday_note_mentions_folded_foreign_spending():
    r = build_result(answered_session(AVION, {EVERYDAY: ["unknown", "unknown"], FOREIGN: 300}))
    assert (
        "Monthly spend on everything else: You weren't sure, so this uses a typical $2,280 a "
        "month. The table line also includes $300 a month of foreign spending." in r["assumptions"]
    )


def test_everyday_rough_note_mentions_folded_typical_foreign():  # Review Focus 1
    r = build_result(
        answered_session(AVION, {EVERYDAY: ["unknown", "between"], FOREIGN: ["unknown", "unknown"]})
    )
    note = next(a for a in r["assumptions"] if a.startswith("Monthly spend on everything else"))
    assert note.endswith("The table line also includes $100 a month of foreign spending.")


def test_no_foreign_sentence_when_foreign_is_zero():
    r = build_result(answered_session(AVION, {EVERYDAY: ["unknown", "unknown"], FOREIGN: 0}))
    assert not any("foreign spending" in a for a in r["assumptions"])


def test_no_foreign_sentence_when_card_earns_on_foreign():  # Review Focus 2
    r = build_result(
        answered_session(WEALTHSIMPLE, {EVERYDAY: ["unknown", "unknown"], FOREIGN: 300})
    )
    assert not any("table line also includes" in a for a in r["assumptions"])


def test_balance_unsure_twice_note_assumes_paid_in_full():
    r = build_result(answered_session(AVION, {"carried_balance": ["unknown", "unknown"]}))
    assert (
        "Balance carried after the due date: You weren't sure, so this assumes you pay your "
        "balance in full each month." in r["assumptions"]
    )
    assert not any("typical $0" in a for a in r["assumptions"])
```

`test_balance_bracket_note_has_no_a_month` already pins Review Focus 3; keep it unchanged. `WEALTHSIMPLE = "wealthsimple_visa_infinite_plus"` (its value model has both `spend:everything_else` and `spend:foreign_currency`).

- [ ] **Step 2: Run and watch them fail**

Run: `uv run pytest tests/agent/test_a_result.py -q`
Expected: the three positive tests FAIL (sentence missing; balance note says "typical $0"); the two "no sentence" tests may already pass. That is expected, because they guard the new code.

- [ ] **Step 3: Implement**

- `_unsure_note`: `kind == "carried_balance"` → `f"{label}: You weren't sure, so this assumes you pay your balance in full each month."`
- `fill_ins`: after the loop, if the card has no earn rule with `category == "foreign_currency"`, the model has a `spend:everything_else` driver with a note (unsure or rough), and the `foreign_spend` driver's value in `values` is above 0, append `f" The table line also includes {money_text(v)} a month of foreign spending."` to that note. Reuse the "folded" test `lines.py` already uses (`not any(rule.category == "foreign_currency" ...)`); factor it into a small shared function in `lines.py` if that keeps one definition.

- [ ] **Step 4: Run and watch them pass**

Run: `uv run pytest tests/agent -q`
Expected: all pass.

- [ ] **Step 5: Commit**: `fix(result): the everyday note counts folded foreign spending; an unsure balance is assumed paid in full`

### Task 2: Follow-up error names the open follow-up (#3)

**Files:**
- Modify: `src/ccva/agent/session.py` (`record_answer`, the `driver_id != self.pending` branch)
- Test: `tests/agent/test_a_session.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_other_question_during_follow_up_names_the_follow_up():
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    with pytest.raises(AgentError) as e:
        s.record_answer("carried_balance", 0)
    msg = str(e.value)
    assert "follow-up" in msg and TRAVEL in msg and '"under", "between", "over"' in msg


def test_bad_value_during_follow_up_keeps_answer_form_error():  # Review Focus 4
    s = at(AVION, TRAVEL)
    s.record_answer(TRAVEL, "unknown")
    with pytest.raises(AgentError) as e:
        s.record_answer(TRAVEL, "lots")
    assert "That question was not asked" not in str(e.value)
```

- [ ] **Step 2: Run and watch the first fail**

Run: `uv run pytest tests/agent/test_a_session.py -q`
Expected: the first test FAILS (the message has no "follow-up"); the second passes already.

- [ ] **Step 3: Implement**: when `self.follow_up` is set, the error is `f'That question was not asked. The current question is {self.pending}, and its "not sure" follow-up is open: offer its ranges again. {self.pending} expects {FOLLOW_UP_FORM}.'`; otherwise unchanged.

- [ ] **Step 4: Run**: `uv run pytest tests/agent -q`, expected all pass.

- [ ] **Step 5: Commit**: `fix(session): the wrong-question error during a follow-up says the follow-up is open`

### Task 3: Remove `decide`'s unused `asked` parameter (#5)

**Files:**
- Modify: `src/ccva/questions/decide.py` (`decide`, `next_question`), `src/ccva/agent/session.py` (two calls)
- Test: `tests/questions/test_q_decide.py`, `tests/agent/a_helpers.py`

- [ ] **Step 1: Change the tests first**: drop the `asked` argument from every `decide(...)` and `next_question(...)` call in the two test files (`decide(card, model, answers, today)`, `next_question(card, model, answers, today)`).
- [ ] **Step 2: Run**: `uv run pytest tests/questions tests/agent -q`. Expected: FAIL with a missing positional argument `today`.
- [ ] **Step 3: Implement**: new signatures `decide(card, model, answers, today) -> Decision` and `next_question(card, model, answers, today) -> Driver | None`. Remove the docstring sentence about `asked`, and update both calls in `session.py`. `grep -rn "decide(\|next_question(" src tests` must show no four-argument call left.
- [ ] **Step 4: Run**: same command, expected all pass.
- [ ] **Step 5: Commit**: `refactor(questions): decide no longer takes the unused asked count`

### Task 4: Default spending limit $16, and docs (#6)

**Files:**
- Modify: `src/ccva/web/settings.py` (`daily_spend_limit_usd: Decimal = Decimal(16)`), `.env.example` (`# DAILY_SPEND_LIMIT_USD=16`), `README.md` (limits table default 16; status line for this work), `docs/DEPLOY.md`
- Test: `tests/web/test_w_store.py::test_settings_defaults_and_env`

- [ ] **Step 1: Change the test**: the expected default becomes `Decimal(16)`.
- [ ] **Step 2: Run**: `uv run pytest tests/web/test_w_store.py -q`. Expected: FAIL (`10 != 16`).
- [ ] **Step 3: Implement the default**, then the docs:
  - `docs/DEPLOY.md` step on the Console limit: "a conversation costs about $0.10" → "a conversation costs $0.10–$0.16".
  - In its "Why these settings" row for `DAILY_SPEND_LIMIT_USD`, add: "At $0.10–$0.16 a conversation, $3 allows about 20–30 conversations a day, well below the 100-conversation limit; that is on purpose."
  - Leave `render.yaml` and its test unchanged.
- [ ] **Step 4: Run**: `uv run pytest tests/web tests/test_render_yaml.py -q`, expected all pass.
- [ ] **Step 5: Commit**: `fix(settings): default spending limit $16 fits the default 100 conversations; deploy notes`

### Task 5: Welcome question says "haven't had it recently" (#2)

**Files:**
- Modify: the five `data/value_models/*.json` `welcome_offer` questions
- Test: `tests/value_model/test_vm_welcome.py`

**Ruling carried from planning:** the validator requires a question to end with "?" (`validate.py`, at most 200 characters), so the spec's two-sentence form becomes one sentence with the same meaning: `Would you be a new cardholder for the <card name> (meaning you haven't had it recently), so you can get its <offer>?`. `<offer>`: Avion "welcome offer"; CIBC Aventura "welcome offer and first-year fee waiver"; the other three "introductory offer" (the old "for new cardholders" is dropped as now redundant, which keeps the longest under 170 characters).

- [ ] **Step 1: Write the failing test** (Review Focus 5):

```python
def test_welcome_question_says_not_had_recently(real_cards):
    for card_id, model in load_all_value_models(VALUE_MODELS_DIR, real_cards).items():
        q = next(d for d in model.drivers if d.id == "welcome_offer").question
        assert q.startswith(f"Would you be a new cardholder for the {real_cards[card_id].name} ")
        assert "(meaning you haven't had it recently)" in q
        assert q.endswith("?") and len(q) <= 200
```

- [ ] **Step 2: Run**: `uv run pytest tests/value_model -q`. Expected: FAIL on the first card.
- [ ] **Step 3: Edit the five questions** to the form above.
- [ ] **Step 4: Run**: `uv run pytest tests/value_model tests/agent tests/questions -q`, expected all pass. Then `uv run pytest tests/eval -q`. Expected: replay tests skip or fail as out of date, because the fingerprint changed. Note which, for Task 6.
- [ ] **Step 5: Commit**: `fix(data): welcome questions say "haven't had it recently"`

### Task 6: Re-record the eval (paid, needs approval) and close out

- [ ] **Step 1: Ask Marzieh** to approve one live eval run (25 conversations, about $3.20). Do not run without a yes.
- [ ] **Step 2: Run it** the same way as the 2026-12-19 run (the command in README's eval section). Expected: 25/25, recordings rewritten, report saved as `eval/reports/2026-12-22-live.md`. Any failure: read the transcript; a check bug gets a test-first fix and a replay; an agent miss goes back to Marzieh before a second paid run.
- [ ] **Step 3: Secret-scan** the recordings and the report (no `sk-ant`, no email). Then add the `docs/PLAN.md` "After Phase 7: small fixes" As-built note with the live result.
- [ ] **Step 4: Full suite in the background**: `CCVA_REQUIRE_BROWSER=1 uv run pytest -q`. Expected: all pass, 0 skipped. Then ruff check and format.
- [ ] **Step 5: Commit**: `eval: re-record for small fixes (25 conversations); docs`
