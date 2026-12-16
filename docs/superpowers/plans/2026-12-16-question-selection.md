# Question Selection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Code that, given a card, its value model and the answers so far, decides the next question to ask or stops with a verdict and a value range.

**Architecture:** A pure package `ccva.questions`. Answers are checked against the value model, turned into calculator profiles, and valued with `calculate()` (`year2_plus.mid`, expected value over yes/no drivers at a fractional chance). Worst/best case come from testing each unknown driver on its own (approach A); the decision follows PLAN.md Phase 4.

**Tech Stack:** Python 3.11+, Pydantic 2, pytest, ruff, uv.

**Spec:** `docs/superpowers/specs/2026-12-16-question-selection-design.md`

## Global Constraints

- Pydantic models `ConfigDict(extra="forbid", frozen=True)`; money and answers are `Decimal`.
- `ccva.questions` imports `ccva.cards`, `ccva.calculator`, `ccva.value_model`; none of them imports `ccva.questions`.
- Pure functions: no files, no network, no clock — `today: date` is a parameter everywhere `calculate()` is reached. No Claude call.
- Every figure is the calculator's `year2_plus.mid` (perks at midpoint value; `redemption_style` always set so points are valued at that level).
- Clear verdict: worst > 0 → `worth_it`; best ≤ 0 → `not_worth_it`. Cap `MAX_QUESTIONS = 8`; `asked` counts every question, "don't know" included.
- Ties go to the driver that comes first in the value model.
- Answer bounds: spend 0–20,000 a month; balance 0–50,000; yes/no exactly 0 or 1; redemption one of the driver's low/typical/high; extra cards a whole number 0–10.

## Review Focus

1. An answer outside the plausible range (grocery $3,000) is used as given, and the range moves with it (test in Task 3).
2. "Don't know" on a yes/no driver or on `redemption_style` keeps it in the range at both ends and it is never asked (Tasks 3 and 4).
3. Every driver answered → no "ask", and low = mid = high (Task 4).
4. `asked` above the cap (9) → `depends`, no error (Task 4).
5. Answers naming a driver from a different card → `AnswerError` (Task 1).

---

### Task 1: Answers and their checks

**Files:**
- Create: `src/ccva/questions/__init__.py` (docstring only for now), `src/ccva/questions/answers.py`
- Test: `tests/questions/q_helpers.py`, `tests/questions/conftest.py`, `tests/questions/test_q_answers.py`

**Interfaces:**
- Produces: `class AnswerError(ValueError)`; `Answers(known: dict[str, Decimal] = {}, dont_know: frozenset[str] = frozenset())`; `check_answers(model: ValueModel, answers: Answers) -> Answers` (returns `answers` unchanged; error messages name the driver id).
- Test helpers (`q_helpers.py`, uniquely named like `vm_helpers`): `TODAY = date(2026, 12, 16)`; `make_card(**overrides) -> CardRecord` (same base card as `tests/value_model/vm_helpers.py`: cash back, 1 % everything_else, no fee, no FX fee, APR 20); `model_for(card, chance="0.5") -> ValueModel` (= `build_drivers(card)` with question `"Q?"` and yes/no typical set to `chance`). `conftest.py` fixtures: `real_cards` (`load_all_cards(data/cards, today=TODAY)`) and `real_models` (`load_all_value_models(data/value_models, real_cards)`).

- [ ] **Step 1: Write the failing tests** (`test_q_answers.py`, Avion model unless stated; each bad case `pytest.raises(AnswerError, match=<driver id>)`):

| Test | `Answers` | Expect |
|---|---|---|
| `test_good_answers_pass` | `known={"spend:travel": 300, "perk:dashpass": 1, "redemption_style": <card mid>, "additional_cards": 2, "carried_balance": 0}`, `dont_know={"spend:everything_else"}` | returned unchanged |
| `test_spend_outside_plausible_range_is_fine` | `spend:travel` 5000 | passes |
| `test_unknown_driver` | `spend:grocery` on Avion | error names `spend:grocery` |
| `test_driver_from_another_card` (Review Focus 5) | `waiver:assets_100k` on Avion | error |
| `test_known_and_dont_know` | `perk:dashpass` in both | error |
| `test_spend_above_bound` | `spend:travel` 20001 | error |
| `test_negative_spend` | `spend:travel` -1 | error |
| `test_balance_above_bound` | `carried_balance` 50001 | error |
| `test_yes_no_must_be_0_or_1` | `perk:dashpass` 0.5 | error |
| `test_redemption_must_be_a_card_level` | `redemption_style` mid + 0.1 | error |
| `test_extra_cards_whole_number` | `additional_cards` 1.5, and 11 | error |
| `test_unknown_dont_know_id` | `dont_know={"perk:lounge"}` | error |

- [ ] **Step 2: Run** `uv run pytest tests/questions -q` — Expected: FAIL (`ccva.questions` missing).
- [ ] **Step 3: Implement** `answers.py`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check . && uv run ruff format --check .` — Expected: all pass.
- [ ] **Step 5: Commit** `git add src/ccva/questions tests/questions && git commit -m "feat(questions): answers and their checks"`

### Task 2: Valuing a set of answers

**Files:**
- Create: `src/ccva/questions/evaluate.py`
- Test: `tests/questions/test_q_evaluate.py`

**Interfaces:**
- Consumes: `ValueModel`, `Driver` (Phase 3); `SpendingProfile`, `calculate`, `round_cents` (Phase 2).
- Produces:
  - `YES_NO_KINDS = ("perk_use", "fee_waiver")`
  - `profile_for(model: ValueModel, values: dict[str, Decimal]) -> SpendingProfile` — `values` covers every driver; yes/no values must be 0 or 1 here; redemption value → the level (`low`/`mid`/`high`) whose cents equals it.
  - `value_at(card, model, values: dict[str, Decimal], today: date) -> Decimal` — `year2_plus.mid`; if any yes/no value is strictly between 0 and 1, enumerate all 0/1 combinations of those drivers, weight each calculator result by the product of `p` or `1 − p` (as `Fraction` or exact `Decimal`), sum, and round once with `round_cents`.
  - `typical_values(model: ValueModel) -> dict[str, Decimal]` — every driver's `plausible_range.typical`.

- [ ] **Step 1: Write the failing tests**

```python
def test_avion_typical_with_perks_no(real_cards, real_models):
    v = typical_values(real_models[AVION]) | {"perk:dashpass": Decimal(0), "perk:petro_canada_savings": Decimal(0)}
    assert value_at(real_cards[AVION], real_models[AVION], v, TODAY) == Decimal("158.10")

def test_avion_typical_is_expected_value(real_cards, real_models):
    # 158.10 + 0.4 x 60 + 0.45 x 22.50 = 192.225 -> 192.23
    assert value_at(real_cards[AVION], real_models[AVION], typical_values(real_models[AVION]), TODAY) == Decimal("192.23")

def test_avion_perks_yes(real_cards, real_models):  # 158.10 + 60 + 22.50
    ... == Decimal("240.60")

def test_wealthsimple_waivers_are_not_additive(real_cards, real_models):
    # spend typical (2430 everything else at 2 % = 583.20 a year); fee 240 a year.
    # none met 343.20; either or both met 583.20; each at 0.5:
    # 0.25 x 343.20 + 0.75 x 583.20 = 523.20
    v = typical_values(m) | {"waiver:assets_100k": Decimal("0.5"), "waiver:direct_deposit_4k": Decimal("0.5")}
    assert value_at(card, m, v, TODAY) == Decimal("523.20")

def test_profile_for_maps_every_kind(real_cards, real_models):
    # Avion: spend -> monthly_spend[ref]; balance; perk 1 -> perks_used; redemption high cents -> "high"; extra cards 2
    ...

def test_matches_calculator_when_all_answered(real_cards, real_models):
    # for every card: values = typical with yes/no set to 1 and redemption at low;
    # value_at == calculate(card, profile_for(m, values), TODAY).year2_plus.mid
```

- [ ] **Step 2: Run** `uv run pytest tests/questions/test_q_evaluate.py -q` — Expected: FAIL (`evaluate` missing).
- [ ] **Step 3: Implement** `evaluate.py`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check .` — Expected: all pass.
- [ ] **Step 5: Commit** `-m "feat(questions): value a set of answers, expected value over yes/no chances"`

### Task 3: Worst case, best case and swings

**Files:**
- Create: `src/ccva/questions/value_range.py`
- Test: `tests/questions/test_q_range.py`

**Interfaces:**
- Consumes: `Answers`, `check_answers` (Task 1); `value_at`, `typical_values` (Task 2); `MoneyRange` (Phase 2).
- Produces:
  - `Swing(driver: Driver, v_low: Decimal, v_high: Decimal)` (frozen Pydantic) with properties `size = abs(v_high − v_low)` and `crosses = (min ≤ 0 < max)`.
  - `unknown_drivers(model, answers) -> list[Driver]` — not in `answers.known` (includes "don't know"), value-model order.
  - `driver_swings(card, model, answers, today) -> list[Swing]` — one per unknown driver: base = typical values overlaid with known answers; `v_low`/`v_high` = `value_at` with that driver at its low/high end.
  - `net_value_range(card, model, answers, today) -> MoneyRange` — calls `check_answers`; bad end = the end with the smaller value (low on a tie); low = all unknowns at bad ends, mid = all unknowns at typical, high = all at good ends (each over the known answers).
- Test-only referee in `q_helpers.py`: `brute_force_range(card, model, answers, today) -> tuple[Decimal, Decimal]` — min and max of `value_at` over every combination of low/high ends of the unknown drivers (`itertools.product`).

- [ ] **Step 1: Write the failing tests**

```python
def test_avion_no_answers_matches_earlier_run(real_cards, real_models):
    r = net_value_range(avion, m, Answers(), TODAY)
    # worst: balance 5,000 at 20.99 % = 1,049.50; fee 120; 3 extra cards 150; FX 2.5 % of 12,000 = 300;
    # points 4,800 + 12,000 = 16,800 at 0.5 cents = 84 -> -1,535.50.
    # best: perks at midpoint value (DashPass 60, Petro-Canada 22.50), points at the high level -> 2,492.88
    # (the "mid" figure of the explanation run, which set both perks used and redemption high).
    assert (r.low, r.high) == (Decimal("-1535.50"), Decimal("2492.88"))
```

```python
@pytest.mark.parametrize("state", ["none", "balance_0", "balance_0_spend_known"])
def test_referee_agrees_on_all_cards(real_cards, real_models, state):
    # "none": Answers(); "balance_0": carried_balance 0;
    # "balance_0_spend_known": balance 0 and every spend driver at its typical value
    for card_id, card in real_cards.items():
        r = net_value_range(card, m, answers, TODAY)
        assert (r.low, r.high) == brute_force_range(card, m, answers, TODAY)

def test_all_answered_collapses(real_cards, real_models):  # Review Focus 3, every card
    assert r.low == r.mid == r.high == value_at(card, m, answered_values, TODAY)

def test_answer_outside_plausible_range_moves_range(real_cards, real_models):  # Review Focus 1
    # CIBC: grocery answered 3000 -> range low and high both above the range with grocery answered 600

def test_dont_know_stays_in_range(real_cards, real_models):  # Review Focus 2
    # Avion, everything known except perk:dashpass and redemption_style marked dont_know:
    # low == value with dashpass 0 and redemption low; high == dashpass 1 and redemption high

def test_swings_list_only_unknowns_in_model_order(...)
def test_swing_crosses_and_size():
    Swing(driver=d, v_low=Decimal(-10), v_high=Decimal(5)) -> crosses True, size 15
    Swing(..., v_low=Decimal(0), v_high=Decimal(5)) -> crosses True (0 counts as not worth it)
    Swing(..., v_low=Decimal(1), v_high=Decimal(5)) -> crosses False
```

- [ ] **Step 2: Run** `uv run pytest tests/questions/test_q_range.py -q` — Expected: FAIL (`value_range` missing).
- [ ] **Step 3: Implement** `value_range.py` and the referee helper.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check .` — Expected: all pass (the referee tests take a few seconds on the 12-driver card; that is fine).
- [ ] **Step 5: Commit** `-m "feat(questions): worst and best case, checked against every combination"`

### Task 4: Deciding the next question

**Files:**
- Create: `src/ccva/questions/decide.py`
- Modify: `src/ccva/questions/__init__.py` (exports), `docs/PLAN.md` (Phase 4 interfaces)
- Test: `tests/questions/test_q_decide.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: `MAX_QUESTIONS = 8`; `Decision(status: Literal["ask", "worth_it", "not_worth_it", "depends"], driver: Driver | None, value_range: MoneyRange)`; `choose_driver(swings: list[Swing], askable: set[str]) -> Driver | None` (crossing swing with the largest size, else largest size; ties → earliest in the list; only ids in `askable`); `decide(card, model, answers, asked: int, today) -> Decision` (order: range → clear verdict → cap → nothing askable → ask); `next_question(card, model, answers, asked, today) -> Driver | None`.
- `__init__.py` exports: `AnswerError`, `Answers`, `Decision`, `MAX_QUESTIONS`, `check_answers`, `decide`, `net_value_range`, `next_question`.

- [ ] **Step 1: Write the failing tests**

```python
def test_choose_prefers_crossing_over_bigger_swing():
    # a: -10..5 (crosses, size 15); b: 100..400 (size 300) -> a
def test_choose_largest_swing_when_none_crosses():
def test_choose_tie_goes_to_first():
def test_choose_skips_not_askable():

def test_clear_worth_it_before_any_question():
    card = make_card(fees={"fx_fee_percent": 0, "purchase_apr": 0, "cash_advance_apr": 22})
    # worst: everything_else low 400 x 12 x 1 % = 48 > 0
    d = decide(card, model_for(card), Answers(), 0, TODAY)
    assert (d.status, d.driver, d.value_range.low) == ("worth_it", None, Decimal("48.00"))

def test_clear_not_worth_it_before_any_question():
    # rate 0 % on everything_else, fee 100 a year, APR 0: best = -100
    assert d.status == "not_worth_it" and d.value_range.high == Decimal("-100.00")

def test_real_cards_ask_balance_first(real_cards, real_models):
    for each card: decide(..., Answers(), 0, TODAY).driver.id == "carried_balance"

def test_one_driver_decides(real_cards, real_models):
    # Avion, everything known except spend:travel and spend:everything_else
    # (balance 0, foreign 0, perks 0, redemption mid, extra cards 0):
    # everything_else: low 400 -> 7,050 points = 70.50 - 120 = -49.50; high 7,800 -> 958.50 - 120 = 838.50 (crosses)
    # travel: 0 -> 153.60; 1,000 -> 303.60 (does not cross) -> everything_else asked
    assert decide(...).driver.id == "spend:everything_else"

def test_cap_on_preferred_with_dont_know(real_cards, real_models):
    # loop: ask, add the driver to dont_know, asked += 1, until status != "ask"
    assert status == "depends" and asked == 8 and len(set(asked_ids)) == 8

def test_dont_know_never_asked_again(...)          # Review Focus 2
def test_asked_above_cap_is_depends(...)           # Review Focus 4: asked=9 -> "depends"
def test_all_answered_never_asks(real_cards, real_models):  # Review Focus 3
    # every driver known (typical, yes/no 0, redemption mid) -> status in {"worth_it", "not_worth_it"}
def test_nothing_askable_is_depends(...)           # every unknown is dont_know, range still crosses 0
def test_next_question_matches_decide(...)
```

- [ ] **Step 2: Run** `uv run pytest tests/questions/test_q_decide.py -q` — Expected: FAIL (`decide` missing).
- [ ] **Step 3: Implement** `decide.py` and the exports.
- [ ] **Step 4: Update `docs/PLAN.md` Phase 4 interfaces:** signatures with `today`, `Decision`, `decide`, `check_answers`, the verdict thresholds (worst > 0, best ≤ 0), perks at midpoint, link to the spec.
- [ ] **Step 5: Run** `uv run pytest -q && uv run ruff check . && uv run ruff format --check .` — Expected: all pass.
- [ ] **Step 6: Commit** `-m "feat(questions): decide the next question or stop"`
