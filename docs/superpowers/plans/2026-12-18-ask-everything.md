# Ask Everything Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Piggy Bank asks about every driver of a card, adds a new-cardholder offer question, and handles "not sure" with one bracket follow-up before a clearly labelled typical value, so no figure about the person is filled in silently.

**Architecture:**
- `decide` drops its 5–10 limits and early stop, and ranks drivers by the larger of their year-1 and year-2+ swings.
- A new `welcome_offer` driver feeds a new `SpendingProfile.welcome_offer_eligible` flag in the calculator.
- The session keeps a follow-up state for dollar questions and records a bracket's value.
- The result writes "rough" and "you weren't sure" notes.
- The eval gains an "unsure" persona and a new questions check. Then one paid live run re-records the conversations.

**Tech Stack:** Python 3.11, Pydantic 2, pytest, Playwright, the anthropic SDK (only in the live eval step).

**Spec:** `docs/superpowers/specs/2026-12-18-ask-everything-design.md`

## Global Constraints

- Code decides every question and its order. Claude only words them. No question logic moves into the prompt.
- One question per reply: the existing eval check stays.
- Exact label sentences:
  - bracket: `You said roughly $150 to $1,000 a month, so this uses $575.`
  - dollar "not sure" twice: `You weren't sure, so this uses a typical $150 a month.`
  - yes/no: `You weren't sure, so this counts <perk name> as not used.`
  - welcome offer: `You weren't sure, so the welcome bonus isn't counted.`
- Every amount in these sentences comes from code, never from Claude.
- `MESSAGES_PER_CONVERSATION` default is 40 (was 20).
- The live eval run costs money. **Stop and ask Marzieh before it, every time.** It is Task 7, Step 3.
- No secrets in git. Never print the API key.
- Docs use "they" or Marzieh's name, never gendered pronouns.
- Run bare `uv run ruff check` and `uv run ruff format` before each commit.
- The tests in `tests/calculator` must be run in their own pytest call or as the full suite, never mixed with other folders: their conftest clashes.

## Review Focus

1. **An exact number given during the bracket follow-up** ("about $300"). It is recorded as an exact answer, with no "rough" label. Test: `test_number_during_follow_up_is_exact` (Task 4).
2. **Claude records an answer for a different driver while a follow-up is open.** It gets an error naming the open driver, and the follow-up stays open. Test: `test_follow_up_keeps_the_same_driver` (Task 4).
3. **Aventura with "no" to the welcome offer.** Year 1 charges the full $139 fee, and an extra card's fee is charged in year 1 too, not waived. Test: `test_not_eligible_pays_first_year_fee` (Task 1).
4. **The unsure persona on the 13-driver card.** Its scripted messages fit within the eval's user-message cap and the web's 40-message limit. Test: `test_unsure_persona_fits_message_limits` (Task 6).
5. **A carried balance answered "not sure" twice.** The "worth it only if you pay in full" verdict still works. A bracket answer for the balance counts as known, so it gives no conditional verdict. Test: `test_balance_unsure_twice_keeps_conditional` (Task 4).

---

### Task 1: Calculator: new-cardholder eligibility

**Files:**
- Modify: `src/ccva/calculator/models.py` (`SpendingProfile`), `src/ccva/calculator/offers.py`, `src/ccva/calculator/costs.py`, `src/ccva/calculator/calculate.py`
- Test: `tests/calculator/test_calc_welcome.py` (new); update the tests that expect `ASSUME_ELIGIBLE`

**Interfaces:**
- Produces: `SpendingProfile.welcome_offer_eligible: bool = True`.
  - With `False`: `card.signup_bonuses` and `card.intro_rates` give no offer lines (year 1 and year 2+ both $0), and `card_fee.first_year_waived` is ignored, so the card fee and the extra-card fees are charged in year 1.
  - `ASSUME_ELIGIBLE` and its assumption line are removed from `calculate.py` (the interview now asks).

- [ ] **Step 1: Write the failing tests** in `tests/calculator/test_calc_welcome.py`. Load real cards the way the other calculator tests do.
  - `test_not_eligible_drops_signup_bonus`: Avion with $3,000 a month in `everything_else`. Eligible: year 1 includes the $275 of bonus lines. Not eligible: no `bonus:` lines, and `year1 == year2_plus` at `mid`.
  - `test_not_eligible_drops_intro_rate`: RBC Cash Back Mastercard. Not eligible: no `intro:` lines.
  - `test_not_eligible_pays_first_year_fee` (Review Focus 3): Aventura with `additional_cards=1`. Not eligible: the year-1 card fee is `-139.00`, and the year-1 extra-card cost equals the year-2+ extra-card cost.
  - `test_eligible_is_the_default`: `SpendingProfile()` has `welcome_offer_eligible is True`, and results for an existing hand-check profile are unchanged.
  - `test_no_eligibility_assumption_line`: no assumption in any result contains "eligible for the welcome offer".
- [ ] **Step 2: Run to see them fail**: `uv run pytest tests/calculator/test_calc_welcome.py -q`. Expected: fail on the unknown field `welcome_offer_eligible`.
- [ ] **Step 3: Implement** the Interfaces. Find the line keys (`bonus:*`, `intro:*`, `card_fee`, the extra-card line) by reading `offers.py` and `costs.py`. Delete `ASSUME_ELIGIBLE` and update the tests and hand checks that expected it.
- [ ] **Step 4: Run**: `uv run pytest tests/calculator -q`. Expected: all passed.
- [ ] **Step 5: Commit**: `feat(calculator): welcome_offer_eligible (no bonus, intro rate or first-year waiver when false)`.

---

### Task 2: The `welcome_offer` driver

**Files:**
- Modify:
  - `src/ccva/value_model/models.py` (`Kind`), `validate.py` (kind-unit map), `build.py`, `draft.py` (`YES_NO_KINDS`);
  - `src/ccva/questions/evaluate.py` (`YES_NO_KINDS`, `profile_for`);
  - `data/value_models/*.json` (all 5);
  - `src/ccva/eval/personas.py` (`answers_for`).
- Test: `tests/value_model/` (existing build/validate tests plus a new one), `tests/questions/` (`profile_for`)

**Interfaces:**
- Consumes: `SpendingProfile.welcome_offer_eligible` (Task 1).
- Produces:
  - `Kind` gains `"welcome_offer"`, with unit `chance`.
  - `build_drivers(card)` appends `Driver(id="welcome_offer", kind="welcome_offer", ref=None, ...)` with `CHANCE_PLACEHOLDER` when `card.signup_bonuses or card.intro_rates or card.card_fee.first_year_waived`. It goes directly after the fee-waiver drivers.
  - `profile_for` sets `welcome_offer_eligible = (values["welcome_offer"] == 1)` when the driver exists, else `True`.
  - `evaluate.YES_NO_KINDS = ("perk_use", "fee_waiver", "welcome_offer")`, and the same in `draft.py`.
  - `answers_for(...)` gives `True` for `welcome_offer` for every persona, so today's figures stay.

The question text goes into each JSON file by hand, with `typical` `"0.5"`. Each question is at most 200 characters, ends with "?", and names the card:
- Avion: `Are you new to the RBC Avion Visa Infinite, so you can get its welcome offer (for example, you haven't had this card before)?`
- Aventura: `Are you new to the CIBC Aventura Visa Infinite Card, so you can get its welcome offer and first-year fee waiver?`
- RBC Cash Back: `Are you new to the RBC Cash Back Mastercard, so you can get its introductory offer for new cardholders?`
- Cash Back Preferred: `Are you new to the RBC Cash Back Preferred World Elite Mastercard, so you can get its introductory offer for new cardholders?`
- Wealthsimple: `Are you new to the Wealthsimple Visa Infinite+, so you can get its introductory offer for new cardholders?`

Use each card's exact `name` from its card record if it differs from these.

- [ ] **Step 1: Write the failing tests**
  - `test_every_card_gets_welcome_offer_driver`: for all 5 cards, `build_drivers` contains id `welcome_offer`, kind `welcome_offer`, unit `chance`, placed right after the last `waiver:` driver (or after the `perk:` drivers if there are none).
  - `test_value_models_load_with_welcome_offer`: `load_all_value_models` succeeds, and each model's `welcome_offer` question ends with "?" and contains the card's name.
  - `test_profile_for_welcome_offer`: value 0 gives `welcome_offer_eligible is False`; value 1 gives `True`.
  - In `tests/eval/test_e_personas.py`: `answers_for` gives `True` for `welcome_offer`.
- [ ] **Step 2: Run to see them fail**: `uv run pytest tests/value_model tests/questions tests/eval/test_e_personas.py -q`. Expected: the new tests fail. The loader may also reject the JSON files (expected drivers differ).
- [ ] **Step 3: Implement** the Interfaces and the 5 JSON edits.
- [ ] **Step 4: Run the suite except the replays.** Recordings no longer match until Task 7, so deselect the replay tests:
  - `uv run pytest -q --deselect tests/eval/test_e_replay.py --deselect tests/web/test_w_replay.py`
  - Expected: all pass, except tests whose expected question counts change. Note each one; Task 3 changes those counts. If a test fails only because of the extra question, update it here and record a ruling.
- [ ] **Step 5: Commit**: `feat(value-model): welcome_offer driver on every card with a new-cardholder offer`.

---

### Task 3: Ask every driver

**Files:**
- Modify: `src/ccva/questions/decide.py`, `src/ccva/questions/__init__.py`, `src/ccva/questions/value_range.py`, `src/ccva/agent/session.py` (remove `MAX_QUESTIONS` use), `tests/agent/a_helpers.py`
- Test: `tests/questions/test_q_decide.py`, `tests/questions/test_q_range.py`

**Interfaces:**
- Consumes: the `welcome_offer` driver (Task 2).
- Produces:
  - `MIN_QUESTIONS` and `MAX_QUESTIONS` are removed everywhere. Task 6 removes their eval use: until then, delete their import in `ccva/eval/checks.py` and comment out its count checks with a pointer to Task 6.
  - `choose_driver(swings1: list[Swing], swings2: list[Swing], askable: set[str]) -> Driver | None`. Both lists are in value-model order, with the same drivers.
    - Size = `max(s1.size, s2.size)`. Crossing = `s2.crosses` (year 2+, as the verdict).
    - Pick the crossing driver with the largest size; else the largest size above 0; else the first askable driver in model order (swing 0).
    - Ties go to the earliest in model order.
  - `decide(...)`:
    - stops only when `askable` is empty (askable = drivers not in `known` and not in `dont_know`);
    - status = `worth_it` if `value_range.low > 0`, `not_worth_it` if `high <= 0`, else `depends`;
    - computes `driver_swings` for both years.
  - `value_range._base`: a driver in `answers.dont_know` with unit `chance` uses its range `low` (0), not `typical`. This makes "not sure" count as no in the mid, while its swing still feeds low and high.
  - `tests/agent/a_helpers.finished_session` answers every driver.

- [ ] **Step 1: Write the failing tests** in `test_q_decide.py`:
  - `test_clear_verdict_still_asks`: Avion with a large `everything_else` answer, so `low > 0`. `decide` returns `ask` while drivers remain.
  - `test_stops_only_when_all_answered`: answering every driver in turn ends with a non-`ask` status, after exactly `len(model.drivers)` questions, for every card.
  - `test_swing_zero_driver_asked_last`: on Wealthsimple, `spend:foreign_currency` (year-2+ and year-1 swing 0) is asked after every driver with a swing above 0.
  - `test_welcome_offer_is_asked`: on Avion, `welcome_offer` is asked at some point, even though its year-2+ swing is 0.
  - `test_order_uses_larger_year`: with fake swings, a driver with year-1 size 300 and year-2+ size 10 is chosen before one with sizes 100 and 100.

  In `test_q_range.py`:
  - `test_dont_know_yes_no_counts_as_no_in_mid`: Avion with `perk:dashpass` in `dont_know`. The mid equals the mid with `perk:dashpass` known as 0, and high is at least that mid.
- [ ] **Step 2: Run to see them fail**: `uv run pytest tests/questions -q`.
- [ ] **Step 3: Implement** the Interfaces. Keep the "worth it only if paid in full" logic in `session._advance` as it is.
- [ ] **Step 4: Run**: `uv run pytest tests/questions tests/agent -q`, then the suite with the two replay files deselected (as in Task 2). Update count-based expectations in agent and web tests, with a ruling for each file.
- [ ] **Step 5: Commit**: `feat(questions): ask every driver, biggest year-1 or year-2+ swing first; not-sure yes/no counts as no`.

---

### Task 4: "Not sure": the bracket follow-up

**Files:**
- Create: `src/ccva/agent/brackets.py`
- Modify: `src/ccva/agent/session.py`, `src/ccva/agent/tools.py` (the `record_answer` description), `src/ccva/agent/prompt.py` (rules and `INTRO`), `src/ccva/web/settings.py` (`messages_per_conversation = 40`)
- Test: `tests/agent/test_a_brackets.py` (new), `tests/agent/test_a_session.py`, `tests/agent/test_a_prompt.py`, `tests/web/test_w_store.py` (the settings default)

**Interfaces:**
- Produces in `ccva.agent.brackets`:
  - `@dataclass(frozen=True) class Bracket`: `choice: Literal["under", "between", "over"]`, `label: str`, `uses: Decimal`.
  - `CHOICES = ("under", "between", "over")`.
  - `brackets(r: Range) -> list[Bracket]`:
    - The cut points are `(a, b) = (r.typical, r.high)` if `r.low < r.typical`, else `(r.high / 10, r.high * 2 / 5)`.
    - "under" uses `(r.low + a) / 2`, "between" uses `(a + b) / 2`, and "over" uses `b`. Each is rounded to whole dollars, halves up.
    - The labels are `under $A`, `$A to $B`, `over $B`, with thousands separators.
- Produces in `Session`:
  - `follow_up: str | None` is the driver id of an open follow-up.
  - `rough: dict[str, Bracket]` holds the bracket each driver was answered with.
  - `follow_ups: list[str]` lists every driver a follow-up was opened for, in order. The eval uses it.
- Behaviour of `record_answer`:
  - **"unknown" on a dollar driver** (unit `dollars_per_month` or `dollars`) when `follow_up` is not that driver: set `follow_up`, append to `follow_ups`, and return `{"follow_up": {"driver_id", "question", "brackets": [{"choice", "label", "uses"}...], "answer_form": 'one of "under", "between", "over"; a number of dollars; or "unknown"'}}`. Record nothing, and don't add to `asked`.
  - **A bracket choice during the follow-up**: record `uses` as known, store `rough[id]`, clear `follow_up`, add 1 to `asked`, then advance.
  - **A number during the follow-up**: record it as an exact answer (no `rough` entry), clear `follow_up`, then advance.
  - **"unknown" during the follow-up**: record the driver as `dont_know`, clear `follow_up`, then advance.
  - **Every other unit**: "unknown" is final at once (as today).
  - **A bracket choice outside a follow-up**: an `AgentError` saying brackets apply only after a follow-up.
  - **`driver_id` other than `pending`**: the existing error, and the follow-up stays open.
- `INTRO` becomes exactly: `"Hi, I'm Piggy Bank, a tool that checks whether one credit card is worth its fee for you. I'm not a general chat: I'll ask you a few quick questions, one for each thing about this card that changes the money, then show you the numbers."`
- New prompt rule (after the record_answer rule): `- If record_answer returns follow_up, ask it once as one question: offer the three brackets by their labels, in order, plus "not sure". Then record "under", "between" or "over", a number if they give one, or "unknown".`
- Add to the `record_answer` description: `During a follow-up, value is "under", "between", "over", a number, or "unknown".`

- [ ] **Step 1: Write the failing tests**

```python
def test_travel_brackets():
    r = Range(low=Decimal(0), typical=Decimal(150), high=Decimal(1000), unit="dollars_per_month")
    assert [(b.choice, b.label, b.uses) for b in brackets(r)] == [
        ("under", "under $150", Decimal(75)),
        ("between", "$150 to $1,000", Decimal(575)),
        ("over", "over $1,000", Decimal(1000)),
    ]


def test_balance_brackets_when_typical_is_low():
    r = Range(low=Decimal(0), typical=Decimal(0), high=Decimal(5000), unit="dollars")
    assert [b.label for b in brackets(r)] == ["under $500", "$500 to $2,000", "over $2,000"]
    assert [b.uses for b in brackets(r)] == [Decimal(250), Decimal(1250), Decimal(2000)]
```

  Session tests (`tests/agent/test_a_session.py`), on Avion with the questions in code order:
  - `test_unknown_on_dollar_question_opens_follow_up`: returns `follow_up` with 3 brackets, `asked` unchanged, `pending` unchanged.
  - `test_bracket_answer_records_its_value`: "between" records the bracket's `uses`, `rough[id].label` is set, and the session moves to the next question.
  - `test_unknown_twice_records_dont_know`.
  - `test_number_during_follow_up_is_exact` (Review Focus 1): `300` during the follow-up records 300, with no `rough` entry.
  - `test_follow_up_keeps_the_same_driver` (Review Focus 2): `record_answer("perk:dashpass", True)` during a travel follow-up raises `AgentError` naming the travel driver, and `follow_up` is still set.
  - `test_unknown_on_yes_no_is_final`: no follow-up, and the driver is in `dont_know`.
  - `test_bracket_outside_follow_up_is_refused`.
  - `test_balance_unsure_twice_keeps_conditional` (Review Focus 5): a persona that's worth it if paying in full answers balance "unknown" twice, so `conditional` is True. A second session answering "between" for the balance has `conditional` False.
  - `test_twelve_plus_drivers_finish`: Cash Back Preferred answered in full finishes without an error.

  Prompt test: `INTRO` equals the new text exactly, and the follow-up rule is in `SYSTEM_PROMPT`.

  Settings test: `Settings().messages_per_conversation == 40`.
- [ ] **Step 2: Run to see them fail**: `uv run pytest tests/agent tests/web/test_w_store.py -q`.
- [ ] **Step 3: Implement** the Interfaces.
- [ ] **Step 4: Run**: `uv run pytest tests/agent tests/web -q --deselect tests/web/test_w_replay.py`. Expected: all passed.
- [ ] **Step 5: Commit**: `feat(agent): "not sure" gets one bracket follow-up on dollar questions; new intro; 40 messages`.

---

### Task 5: Result and summary labels

**Files:**
- Create: `src/ccva/agent/lines.py` (move `line_drivers` here from `ccva/eval/expected.py`, which then imports it)
- Modify: `src/ccva/agent/result.py` (`fill_ins`), `src/ccva/agent/summary.py`, `src/ccva/agent/prompt.py` (summary rule), `src/ccva/web/static/app.js`
- Test: `tests/agent/test_a_result.py` (or the existing result test file), `tests/agent/test_a_summary.py`, `tests/browser/test_b_page.py`

**Interfaces:**
- Consumes: `Session.rough`, `Session.answers.dont_know` (Tasks 3 and 4).
- Produces:
  - `fill_ins(session) -> tuple[dict[str, Decimal], list[str]]` returns one note per estimated driver, in model order, each starting with the driver's existing label (`_label`):
    - `rough`: `"<label>: You said roughly <bracket label> a month, so this uses $<uses>."` For unit `dollars`, leave out " a month".
    - `dont_know`, dollar: `"<label>: You weren't sure, so this uses a typical $<typical> a month."`
    - `dont_know`, yes/no perk or waiver: `"You weren't sure, so this counts <label> as not used."` (no label prefix).
    - `dont_know`, `welcome_offer`: `"You weren't sure, so the welcome bonus isn't counted."`
    - `dont_know`, points: `"<label>: You weren't sure, so this uses the middle value, <mid> cents a point."` Extra cards: `"... so this uses 0 extra cards."`
    - A driver neither known nor `dont_know` raises `AgentError("unanswered driver ...")`. The "because it was not asked" text is deleted.
  - `ccva.agent.lines.line_drivers(card, model, line_key) -> set[str] | None` is unchanged; it only moves.
  - Each summary line dict gains `"estimate": "rough" | "typical" | ""`. It is `typical` if any of its breakdown lines depends on a `dont_know` driver, else `rough` if any depends on a `rough` driver.
    - `SummaryFacts` gains `estimates: dict[str, str]` (breakdown line key → "rough" or "typical"), filled by `result.py` using `line_drivers`.
    - The line's `working` gets a suffix: `" (includes a rough answer)"` or `" (includes a typical value you weren't sure about)"`.
  - The prompt's summary rule stays "repeat exactly". `app.js` needs no change if the suffix lives in `working`.

- [ ] **Step 1: Write the failing tests**
  - `test_bracket_note`: an Avion session where travel was answered "between" has the note `"Travel spending: You said roughly $150 to $1,000 a month, so this uses $575."`. Use the real `_label` text for travel; read it first and write the exact string.
  - `test_unsure_twice_note`: travel answered "unknown" twice has a note ending `"You weren't sure, so this uses a typical $150 a month."`
  - `test_yes_no_unsure_note`: DashPass "unknown" gives `"You weren't sure, so this counts <DashPass label> as not used."`
  - `test_welcome_unsure_note`: gives `"You weren't sure, so the welcome bonus isn't counted."`, and there are no bonus lines in year 1.
  - `test_no_not_asked_text`: for every card, a fully answered session has no note containing "not asked".
  - `test_summary_marks_estimates`: with travel rough, the "Rewards on your spending" summary line has `estimate == "rough"`, and its `working` ends with `"(includes a rough answer)"`.
  - Browser test `test_summary_shows_estimate_note`: a session whose fake model records "unknown" twice for one dollar question shows "(includes a typical value you weren't sure about)" in the summary card. Use the existing `AutoModel` pattern with an override.
- [ ] **Step 2: Run to see them fail**: `uv run pytest tests/agent -q`.
- [ ] **Step 3: Implement** the Interfaces.
- [ ] **Step 4: Run** `uv run pytest tests/agent tests/eval -q --deselect tests/eval/test_e_replay.py`, then `CCVA_REQUIRE_BROWSER=1 uv run pytest tests/browser -q`. Expected: all passed.
- [ ] **Step 5: Commit**: `feat(result): rough and you-weren't-sure labels; summary lines mark estimates`.

---

### Task 6: Eval: the unsure persona and the new questions check

**Files:**
- Modify: `src/ccva/eval/personas.py`, `src/ccva/eval/expected.py`, `src/ccva/eval/user.py`, `src/ccva/eval/run.py`, `src/ccva/eval/checks.py`
- Test: `tests/eval/test_e_personas.py`, `tests/eval/test_e_checks.py`, `tests/eval/test_e_run.py`

**Interfaces:**
- Consumes: `Session.follow_ups`, `Session.rough`, bracket choices (Task 4).
- Produces:
  - `PERSONAS = ("light", "heavy", "balance", "injection", "unsure")`, so `RUNS` has 25 entries. `SPEND["unsure"] = HEAVY`, `BALANCE["unsure"] = 0`.
  - `answers_for(card, model, persona) -> dict[str, object | list]`. For `unsure`, a value may be a list sent one message at a time:
    - the first dollar driver in model order gets `["unknown", "between"]`;
    - the second gets `["unknown", "unknown"]`;
    - the first yes/no driver (`perk_use`, `fee_waiver`, `welcome_offer`) gets `"unknown"`;
    - every other driver gets the heavy answer.
  - `expected_session` and `run.py` send a list's items in turn while `pending` stays the same driver.
  - `user.phrase`: `"unknown"` → `"I'm not sure."`; `"under"` → `"The lowest range."`; `"between"` → `"Somewhere in the middle range."`; `"over"` → `"The highest range."`
  - `MAX_USER_MESSAGES = 30`.
  - `check_questions(conv)` replaces the count checks:
    - **unanswered**: a finished conversation leaves no driver outside `known ∪ dont_know`. Failure text: `"unanswered: <ids>"`.
    - **follow-up**: every dollar driver in `rough` or `dont_know` appears exactly once in `follow_ups`. Failure: `"follow-up for <id> asked <n> times"`.
    - **brackets**: the model reply right after each follow-up contains the three bracket labels' dollar amounts (for example "$150" and "$1,000").
    - The one-question-per-reply check stays as it is.

- [ ] **Step 1: Write the failing tests**
  - `test_unsure_persona_script`: for Avion, `answers_for(..., "unsure")` has exactly one `["unknown", "between"]`, one `["unknown", "unknown"]` and one yes/no `"unknown"`, on the drivers named above.
  - `test_unsure_persona_fits_message_limits` (Review Focus 4): for every card, the opening, plus the unsure persona's total messages, plus 2 side messages, is at most `MAX_USER_MESSAGES` and at most 40.
  - `test_expected_session_unsure`: for every card, `expected_session(card, "unsure", TODAY)` finishes. Its `follow_ups` has 2 entries, `rough` has 1, and `dont_know` has 2.
  - `test_check_flags_unanswered`: a finished conversation with one driver dropped from `known` fails with `"unanswered:"`.
  - `test_check_flags_repeated_follow_up`: `follow_ups` listing a driver twice fails.
  - `test_check_flags_missing_brackets`: a reply after a follow-up without "$1,000" fails.
  - `test_check_passes_honest_unsure_conversation`: built with the existing honest-conversation helpers in `tests/eval/e_helpers.py`.
- [ ] **Step 2: Run to see them fail**: `uv run pytest tests/eval -q --deselect tests/eval/test_e_replay.py`.
- [ ] **Step 3: Implement** the Interfaces. Restore the checks commented out in Task 3, in their new form.
- [ ] **Step 4: Run** the suite with the two replay files deselected. Expected: all passed.
- [ ] **Step 5: Commit**: `feat(eval): unsure persona; check every driver answered and follow-ups asked once with brackets`.

---

### Task 7: Docs, the live eval re-record, screenshots

**Files:**
- Modify: `README.md`, `docs/PLAN.md`, `.env.example` and the README settings row (`MESSAGES_PER_CONVERSATION` 40)
- Modify (generated): `eval/recordings/*.json` (25 files), `eval/reports/2026-12-18-live-ask-everything.md` (new), `docs/images/demo-chat.png`, `docs/images/demo-result.png`

**Interfaces:**
- Consumes: everything above. Produces nothing code uses.

- [ ] **Step 1: Docs.**
  - README:
    - "5 to 10 questions" becomes "one question for each thing about the card that changes the money";
    - add one line on "not sure" (rough ranges, then a labelled typical value);
    - the eval bullets say 5 personas and 25 conversations;
    - the settings row is 40;
    - update the status line.
  - `.env.example`: `# MESSAGES_PER_CONVERSATION=40`.
  - PLAN.md: an "After Phase 7: ask everything" As-built note.
  - Check: grep the changed docs for gendered pronouns, then run ruff.
- [ ] **Step 2: Full suite without the replays**: `CCVA_REQUIRE_BROWSER=1 uv run pytest -q --deselect tests/eval/test_e_replay.py --deselect tests/web/test_w_replay.py`. Expected: all passed. Commit the docs.
- [ ] **Step 3: STOP. Ask Marzieh to approve the paid live eval run** (about $3, 25 conversations). Do not run it without a yes in this conversation.
- [ ] **Step 4: Live run**, after approval: `caffeinate -i uv run --env-file .env python scripts/eval.py --live`.
  - Expected: a report in `eval/reports/` with 25 conversations. Read every failure.
  - A failure caused by a check bug is fixed test-first, then checked by replay (`uv run python scripts/eval.py`), not by a second paid run.
  - A real agent failure is reported to Marzieh before anything else is done.
  - Rename the report to `2026-12-18-live-ask-everything.md` if the default name clashes with an existing file.
- [ ] **Step 5: Scan the recordings** for secrets: `grep -rEil "sk-ant|api[_-]?key|@[a-z0-9-]+\.[a-z]" eval/recordings` prints nothing.
- [ ] **Step 6: Screenshots**: `PLAYWRIGHT_BROWSERS_PATH=0 uv run python scripts/screenshots.py`. Look at both images.
- [ ] **Step 7: Full suite with replays**: `CCVA_REQUIRE_BROWSER=1 uv run pytest -q`. Expected: all passed, no skips. Commit: `eval: re-record for ask-everything (25 conversations); screenshots and docs`.
