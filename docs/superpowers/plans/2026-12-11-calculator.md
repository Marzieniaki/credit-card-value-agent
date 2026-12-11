# Phase 2 Calculator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A pure function `calculate(card, profile, today) -> ValueResult` that values one card for one person, exact to the cent, with a labelled breakdown, year 1 and year 2+ ranges and the break-even point.

**Architecture:** A package `ccva.calculator` with one small module per group of rules (earning, offers, costs, break-even). Each module returns plain intermediate lines; `calculate.py` values them at low/mid/high, rounds each line and adds the totals. Approach 1 of the design (annual totals with even spending).

**Tech Stack:** Python 3.11+, Pydantic 2, `decimal.Decimal`, pytest, ruff, uv.

**Spec:** [docs/superpowers/specs/2026-12-11-calculator-design.md](../specs/2026-12-11-calculator-design.md). Read it alongside this plan. Rule numbers (R1–R12) below refer to its "Rules" section.

## Global Constraints

- Money and rates are `decimal.Decimal`, never `float`. Build values with `Decimal("…")` or `Decimal(int)`.
- Rounding: each breakdown line is rounded to cents with `ROUND_HALF_UP` (`quantize(Decimal("0.01"), ROUND_HALF_UP)`), and totals are sums of rounded lines (R12).
- Public Pydantic models are `frozen=True` and `extra="forbid"`, as in `ccva.cards.schema._Strict`.
- `ccva.calculator` imports only the standard library, `pydantic`, `ccva.cards` and itself (PLAN Phase 2).
- Signs: rewards are positive; fees, the FX fee and interest are negative.
- Pure: no file or network access, and no `date.today()` (`today` is a parameter).
- TDD: each test is run and seen to fail before the code that makes it pass. Commit at the end of every task. Run `uv run ruff check && uv run ruff format --check && uv run pytest -q` before each commit.
- Plain-language labels, notes and assumptions (the user is a beginner; Phase 6 shows them on screen).

## Review Focus

1. A profile with a negative spend, an unknown category name or a negative extra-card count must be **rejected** with a clear error, not computed. Task 1 adds `test_profile_rejects_bad_input`.
2. A profile that names a perk or fee waiver the card doesn't have is **ignored**, so one profile can be reused across cards. Task 4 adds `test_unknown_perk_and_waiver_ids_are_ignored`.
3. A **stale** card still produces numbers, with `freshness == "stale"`, so that the app (not the calculator) decides to withhold the verdict. Task 6 adds `test_stale_card_still_calculates`.
4. A very large spend ($20,000 a month in one capped category) must give exact numbers with no rounding drift. Task 2 adds `test_large_spend_over_monthly_cap_is_exact`.
5. Spend only in categories the card has no rule for falls to `everything_else`, and is never lost. Task 2 adds `test_category_without_rule_uses_everything_else`.

---

## File Structure

| File | Responsibility |
|---|---|
| `src/ccva/calculator/__init__.py` | Public exports: `SpendingProfile`, `MoneyRange`, `BreakdownLine`, `BreakEven`, `ValueResult`, `calculate` |
| `src/ccva/calculator/models.py` | The public Pydantic models |
| `src/ccva/calculator/earn.py` | R1–R4: which rule applies, caps, shared caps, chosen categories |
| `src/ccva/calculator/costs.py` | R8–R11: card fee, waivers, extra cards, FX fee, interest, perks |
| `src/ccva/calculator/offers.py` | R6–R7: sign-up bonus parts and intro rates |
| `src/ccva/calculator/calculate.py` | R5 and R12: valuing, rounding, totals, assumptions, `calculate()` |
| `src/ccva/calculator/break_even.py` | Break-even search |
| `tests/calculator/conftest.py` | Fixtures: `make_card`, `sample_card`, `light_profile`, `heavy_profile` |
| `tests/calculator/test_calc_*.py` | One test file per module (unique names, because `tests/` has no `__init__.py`) |
| `tests/hand_checks/<card_id>.md` | Hand-worked cases for the 5 real cards |

---

### Task 1: Public models, test fixtures and the import boundary

**Files:**
- Create: `src/ccva/calculator/__init__.py`, `src/ccva/calculator/models.py`
- Create: `tests/calculator/conftest.py`, `tests/calculator/test_calc_models.py`

**Interfaces:**
- Consumes: `ccva.cards.schema.Category`, `ccva.cards.Freshness`, `ccva.cards.schema.CardRecord`.
- Produces (in `models.py`, re-exported from `ccva.calculator`):
  - `SpendingProfile` with fields `monthly_spend: dict[Category, Decimal≥0] = {}`, `carried_balance: Decimal≥0 = 0`, `perks_used: frozenset[str] = frozenset()`, `fee_waivers_met: frozenset[str] = frozenset()`, `additional_cards: int≥0 = 0`, `redemption_style: Literal["low","mid","high"] | None = None`.
  - Method `SpendingProfile.spend(category) -> Decimal` (returns 0 if missing) and property `total_monthly_spend -> Decimal`.
  - `MoneyRange(low: Decimal, mid: Decimal, high: Decimal)`, with class method `MoneyRange.flat(x)` (all three = x), and `__add__`.
  - `BreakdownLine(key: str, label: str, kind: Literal["earn","intro","bonus","perk","fee","fx_fee","interest"], year1: MoneyRange, year2_plus: MoneyRange, basis: Literal["card_term","user_given","assumption"], note: str = "")`.
  - `BreakEven(low: Decimal | None, mid: Decimal | None, high: Decimal | None)`.
  - `ValueResult(card_id: str, year1: MoneyRange, year2_plus: MoneyRange, lines: list[BreakdownLine], break_even: BreakEven, value_without_perks: MoneyRange, assumptions: list[str], freshness: Freshness)`.
- Fixtures in `tests/calculator/conftest.py`:
  - `make_card(**changes) -> CardRecord`: deep-copies `BASE_CARD`, applies `changes` as top-level key replacements, then calls `CardRecord.model_validate`.
  - `BASE_CARD` is a valid cash-back card: `id "test_card"`, `last_verified 2026-12-01`, one source `https://example.com/terms` retrieved 2026-12-01, `card_fee {amount 0, annual, additional_card 0, first_year_waived false, waivers []}`, `earn_rules [{everything_else, 1, percent, cap null, rate_after_cap null}]`, empty lists for the other list fields, `fees {fx 0, purchase_apr 20, cash_advance_apr 22}`.
  - `sample_card`: `load_card` of `tests/fixtures/cards/example_maple_rewards_visa.json`.
  - `TODAY = date(2026, 12, 7)` (module constant).
  - `light_profile` / `heavy_profile`: the design's two personas, with spend exactly as in its table.

- [ ] **Step 1: Write the failing tests** in `test_calc_models.py`:
  - `test_profile_defaults`: `SpendingProfile()` gives `spend("grocery") == 0`, `total_monthly_spend == 0` and `redemption_style is None`.
  - `test_profile_total_includes_foreign_currency`: `{"grocery": 100, "foreign_currency": 50}` gives a total of `Decimal(150)`.
  - `test_profile_rejects_bad_input`: parametrised over `{"monthly_spend": {"grocery": -1}}`, `{"monthly_spend": {"groceries": 10}}` and `{"additional_cards": -1}`. Each raises `pydantic.ValidationError`.
  - `test_personas_match_design`: `light_profile.total_monthly_spend == 1000` and `heavy_profile.total_monthly_spend == 4850`.
  - `test_money_range_add_and_flat`: `MoneyRange.flat(Decimal(5)) + MoneyRange(low=1, mid=2, high=3) == MoneyRange(low=6, mid=7, high=8)`.
  - `test_calculator_imports_only_allowed_modules`:
    - Parse every `src/ccva/calculator/*.py` with `ast`.
    - Collect the top-level module of each `import` / `from` (resolving `ccva.x` to `ccva.x`).
    - Assert that each is in `sys.stdlib_module_names`, is `pydantic`, or starts with `ccva.cards` or `ccva.calculator`.
- [ ] **Step 2: Run** `uv run pytest tests/calculator -q`. Expected: errors, `ModuleNotFoundError: ccva.calculator`.
- [ ] **Step 3: Implement** `models.py` and `__init__.py` with the interfaces above. `__init__` exports `calculate` only from Task 6 on; until then export the models.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass (79 existing + new).
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): add profile and result models"`

---

### Task 2: Earning: rule choice and single-rule caps (R1, R2)

**Files:**
- Create: `src/ccva/calculator/earn.py`, `tests/calculator/test_calc_earn.py`

**Interfaces:**
- Consumes: `CardRecord`, `SpendingProfile`.
- Produces:
  - A frozen dataclass `EarnLine(key: str, label: str, units: Decimal)`:
    - `units` are yearly **reward units**: points for a points card, dollars for a cash-back card (percent ÷ 100 is already applied).
    - `key` is the earn rule's category; for chosen categories (Task 3) it is `f"chosen:{category}"`.
  - `annual_earn(card: CardRecord, monthly_spend: Mapping[Category, Decimal]) -> list[EarnLine]`:
    - one line per earn rule, in `card.earn_rules` order, even when its spend is 0;
    - then one line per picked chosen category;
    - categories with no rule are added into the `everything_else` line (R1).
  - `normal_rate(card: CardRecord, category: Category, monthly_spend: Mapping[Category, Decimal]) -> Decimal`: units per dollar before any cap, for the rule R1 picks (used by Task 5's `replaces` intro rates).
  - `point_values(card: CardRecord, profile: SpendingProfile) -> MoneyRange`: dollars per reward unit. Cash back gives 1/1/1. Points give `cents_per_point/100` at low/mid/high, or all three at `redemption_style` when it is set. It lives here, not in `calculate.py`, so `break_even.py` can use it without a circular import.
  - `cap_bend_points(card: CardRecord, mix: Mapping[Category, Decimal]) -> list[Decimal]`:
    - `mix` holds spend shares that sum to 1;
    - returns the **total monthly spend** values at which a cap starts to bind, for every single-rule cap, shared cap and chosen-category cap;
    - an annual cap gives `cap / 12 / share`; categories with share 0 give no point.

- [ ] **Step 1: Write the failing tests** (card built with `make_card`, spends in dollars a month):
  - `test_everything_else_only`: 1% card, `everything_else` 1000 → one line `everything_else`, units `Decimal("120")`.
  - `test_category_rule_and_fallback`: rules grocery 2% and everything_else 1%; spend grocery 500, dining 100 → `grocery` 120, `everything_else` 12.
  - `test_category_without_rule_uses_everything_else`: spend only `streaming` 50 on the 1% card → `everything_else` 6.
  - `test_foreign_currency_fallback_and_own_rule`:
    - foreign 300 with no rule → `everything_else` 36;
    - with a `foreign_currency` rule at 0 → `foreign_currency` 0 and `everything_else` 0.
  - `test_monthly_cap_exact_and_one_over`: grocery 4% cap 1000 monthly, after 1. Spend 1000 → 480; spend 1001 → `Decimal("480.12")`.
  - `test_annual_cap`: grocery 5% cap 6000 annual, after 1; spend 600 → 300 + 12 = `Decimal("312")`.
  - `test_large_spend_over_monthly_cap_is_exact`: same card as the monthly-cap test; spend grocery 20000 → `480 + 19000 × 12 × 0.01 = Decimal("2760")`.
  - `test_points_card_units_are_points`: `sample_card`, spend grocery 600, dining 200, everything_else 1000 → 28800, 7200, 12000.
  - `test_point_values`:
    - `sample_card` → `MoneyRange(low=Decimal("0.005"), mid=Decimal("0.01"), high=Decimal("0.015"))`;
    - with `redemption_style="high"` → all three `Decimal("0.015")`;
    - a cash-back card → all three 1.
  - `test_normal_rate`: grocery 2% → `Decimal("0.02")`; a category with no rule → the everything_else rate `Decimal("0.01")`; on `sample_card`, grocery → `Decimal(4)`.
  - `test_cap_bend_points_monthly_and_annual`:
    - grocery monthly cap 1000, mix grocery 0.5 / everything_else 0.5 → `[Decimal(2000)]`;
    - an annual cap 6000 with grocery share 1 → `[Decimal(500)]`.
- [ ] **Step 2: Run** `uv run pytest tests/calculator/test_calc_earn.py -q`. Expected: fails with `ModuleNotFoundError: ccva.calculator.earn`.
- [ ] **Step 3: Implement** `earn.py`. Per-dollar units: `rate / 100` for `percent`, `rate` for `points_per_dollar`. Monthly caps are applied to one month's spend then × 12; annual caps to the yearly spend.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): earn rates with caps"`

---

### Task 3: Shared caps and chosen categories (R3, R4)

**Files:**
- Modify: `src/ccva/calculator/earn.py`
- Modify: `tests/calculator/test_calc_earn.py`

**Interfaces:**
- Consumes and produces: Task 2's `annual_earn`, `normal_rate` and `cap_bend_points`, with the same signatures; this task adds behaviour to them.

- [ ] **Step 1: Write the failing tests**:
  - `test_shared_annual_cap_split_by_share`:
    - grocery 3%, gas 2%, everything_else 1%; shared cap [grocery, gas] 12000 annual, `rate_after_cap` 1;
    - spend grocery 1000, gas 500 → `grocery` 280 (8000@3% + 4000@1%), `gas` 100 (4000@2% + 2000@1%).
  - `test_shared_cap_not_reached`: same card, grocery 500, gas 250 → grocery 180, gas 60.
  - `test_shared_monthly_cap`: grocery 3%, gas 2%, shared cap 1000 monthly, after 1; grocery 600, gas 600 → grocery 192, gas 132.
  - `test_chosen_category_picks_best`:
    - choose 1 of [dining, travel] at 3%, no cap; spend dining 200, travel 100;
    - → line `chosen:dining` 72; travel goes to `everything_else` 12; `normal_rate(card, "dining", spend) == Decimal("0.03")`.
  - `test_chosen_category_tie_takes_first_option`: zero spend → line `chosen:dining` with units 0.
  - `test_cap_bend_points_include_shared_cap`: shared cap 12000 annual, mix grocery 0.5 / gas 0.5 → contains `Decimal(1000)`.
- [ ] **Step 2: Run** `uv run pytest tests/calculator/test_calc_earn.py -q`. Expected: the 6 new tests fail.
- [ ] **Step 3: Implement**:
  - **Shared caps:** for categories in a shared cap, compute combined spend per period; the capped part is split in proportion to each category's spend (design R3); the rest earns the shared `rate_after_cap`.
  - **Chosen categories:** for each option, gain = earnings at the choice (with its cap) − earnings at the fallback; take the top `choose` by gain, keeping `options` order on ties (a stable sort on −gain).
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): shared caps and chosen categories"`

---

### Task 4: Costs and perks (R8–R11)

**Files:**
- Create: `src/ccva/calculator/costs.py`, `tests/calculator/test_calc_costs.py`

**Interfaces:**
- Produces:
  - A frozen dataclass `CostLine(key: str, label: str, kind: Literal["fee","fx_fee","interest"], year1: Decimal, year2_plus: Decimal, basis: str, note: str = "")`, with negative amounts and no rounding yet.
  - `cost_lines(card: CardRecord, profile: SpendingProfile) -> list[CostLine]`, with keys:
    - `"card_fee"`: always present, even at $0;
    - `"additional_cards"`: only if `additional_cards > 0`;
    - `"fx_fee"`: only if foreign spend > 0 and the FX percentage > 0;
    - `"interest"`: only if the balance > 0, with basis `"user_given"`.
  - `perk_lines(card: CardRecord, profile: SpendingProfile) -> list[BreakdownLine]`:
    - one line per counted perk, key `f"perk:{id}"`, kind `"perk"`, basis `"assumption"`;
    - the same range in both years: `low`, `(low+high)/2`, `high`.

- [ ] **Step 1: Write the failing tests**:
  - `test_annual_fee`: 120 annual → `card_fee` −120 / −120.
  - `test_first_year_waived`: −0 in year 1, −120 in year 2+ (compare with `== 0`).
  - `test_monthly_fee`: 20 monthly → −240 / −240.
  - `test_full_waiver_met`: monthly 20 with waiver `assets_100k` (20), met → 0 / 0.
  - `test_two_waivers_met_do_not_stack`: both waivers (20 and 20) met → 0, not +240.
  - `test_partial_waiver`: waiver 10 of 20 monthly → −120.
  - `test_additional_cards_ignore_first_year_waiver`: additional 50, `first_year_waived` true, 2 cards → `additional_cards` −100 / −100.
  - `test_fx_fee`: fx 2.5, foreign 300 → −90 both years.
  - `test_interest`: balance 1000, apr 20.99 → `Decimal("-209.90")` both years, basis `user_given`.
  - `test_perk_counted_only_when_confirmed`:
    - perk `lounge_passes` 0–80 needing confirmation: not in `perks_used` → no line;
    - in `perks_used` → range 0 / 40 / 80.
  - `test_perk_without_confirmation_always_counts`: a 0–0 insurance perk with `requires_user_confirmation` false → a line with 0 / 0 / 0.
  - `test_unknown_perk_and_waiver_ids_are_ignored`: `perks_used={"nope"}`, `fee_waivers_met={"nope"}` → no perk line, full fee.
- [ ] **Step 2: Run** `uv run pytest tests/calculator/test_calc_costs.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement** `costs.py` per design R8–R11. The largest met `waived_amount` applies, and it never exceeds `amount`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): fees, waivers, FX fee, interest and perks"`

---

### Task 5: Welcome offers: bonus parts and intro rates (R6, R7)

**Files:**
- Create: `src/ccva/calculator/offers.py`, `tests/calculator/test_calc_offers.py`

**Interfaces:**
- Consumes: `earn.normal_rate`.
- Produces:
  - A frozen dataclass `OfferLine(key: str, label: str, kind: Literal["bonus","intro"], units: Decimal, is_points: bool, note: str)`. It applies to year 1 only. `units` is 0 when the part is not reached or has expired, and the `note` always says why.
  - `bonus_lines(card: CardRecord, profile: SpendingProfile, today: date) -> list[OfferLine]`: key `f"bonus:{index}"`. `is_points` is true when `unit == "points"`.
  - `intro_lines(card: CardRecord, profile: SpendingProfile, today: date) -> list[OfferLine]`: key `f"intro:{index}"`. Units are in the card's reward currency (`is_points` = points card).

- [ ] **Step 1: Write the failing tests** (`TODAY = 2026-12-07`):
  - `test_bonus_reached_exactly`: min 3000, window 3, `once`, 20000 points (points card); total spend 1000 → units 20000.
  - `test_bonus_not_reached`: spend 999 → units 0; the note contains `"not reached"`.
  - `test_bonus_counts_foreign_spend`: spend everything_else 900, foreign 100 → reached.
  - `test_bonus_min_zero_needs_a_purchase`: min 0 → 0 with zero spend; the full amount with spend 1.
  - `test_bonus_each_month`: 500 dollars, `each_month`, window 12, min 1000. Spend 1000 → 6000; spend 999 → 0.
  - `test_expired_bonus_left_out`: `offer_ends` 2026-12-01 → units 0; the note contains `"ended"`.
  - `test_intro_adds_with_spend_cap` (RBC pattern): cash back; intro all, 5% `adds`, 6 months, cap 2000; total spend 1000 → units `Decimal("100")`.
  - `test_intro_replaces_weeks` (Wealthsimple pattern): everything_else 2%; intro all, 5% `replaces`, 5 weeks, cap 10000; spend 5200 → 62400 × 5/52 = 6000 → units `Decimal("180")`.
  - `test_intro_listed_categories`:
    - grocery rule 1%, everything_else 1%; intro [grocery] 10% `replaces`, 3 months, no cap;
    - spend grocery 400, everything_else 600 → `Decimal("108")`.
  - `test_expired_intro_left_out`: `offer_ends` 2026-12-01 → 0, note contains `"ended"`.
- [ ] **Step 2: Run** `uv run pytest tests/calculator/test_calc_offers.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement** `offers.py` per design R6–R7:
  - The year share is `Decimal(weeks)/52` or `Decimal(months)/12`.
  - A spend cap is split across the covered categories in proportion to their spend.
  - The `replaces` extra uses `normal_rate`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): welcome bonuses and intro rates"`

---

### Task 6: `calculate()`: valuing, rounding, totals and assumptions (R5, R12)

**Files:**
- Create: `src/ccva/calculator/calculate.py`, `tests/calculator/test_calc_calculate.py`
- Modify: `src/ccva/calculator/__init__.py` (export `calculate`)

**Interfaces:**
- Consumes: everything above. Until Task 7 exists, `break_even` is filled with `BreakEven(low=None, mid=None, high=None)`; Task 7 replaces it.
- Produces:
  - `calculate(card: CardRecord, profile: SpendingProfile, today: date) -> ValueResult`. It values lines with `earn.point_values` (Task 2).
- Line order in the result: earn lines, intro, bonus, perks, card fee, extra cards, FX fee, interest.
- Assumption sentences. Tests check them by these substrings:
  - `"point values"`: points card, always;
  - `"eligible for the welcome offer"`: any bonus or intro line with units > 0;
  - `"first month"`: a monthly fee;
  - `"available every year"`: any perk counted;
  - `"extra cards"`: `additional_cards > 0` and `first_year_waived`;
  - `"intro rate"`: a `replaces` intro rate on a category that also has a cap;
  - `"spending is spread evenly"`: always.

- [ ] **Step 1: Write the failing tests**:
  - `test_sample_card_matches_data_md`: `sample_card` with spend grocery 600, dining 200, everything_else 1000 → `year1 == MoneyRange(low=220, mid=560, high=900)` and `year2_plus == MoneyRange(low=120, mid=360, high=600)`.
  - `test_totals_equal_sum_of_rounded_lines`: same inputs; for each year and level, the total == the sum of the line amounts.
  - `test_cash_back_range_is_flat`: on a cash-back card, `low == mid == high` for year 2+.
  - `test_redemption_style_collapses_range`: `sample_card` with `redemption_style="high"` → year 2+ low = mid = high = 600.
  - `test_round_half_up`: purchase_apr `Decimal("1.0005")`, balance 1000 → interest line `Decimal("-10.01")`.
  - `test_large_balance_makes_value_negative`: `sample_card`, same spend, balance 50000 (apr 20.99) → `year2_plus.high < 0`.
  - `test_zero_spend`: `sample_card`, empty profile → year 1 and year 2+ all `-120`; the bonus line is 0 with a "not reached" note.
  - `test_value_without_perks`: `sample_card`, DATA.md spend, `perks_used={"lounge_passes"}` (0–80) → `year2_plus == MoneyRange(low=120, mid=400, high=680)` and `value_without_perks == MoneyRange(low=120, mid=360, high=600)`.
  - `test_assumptions_listed`: `sample_card` → contains `"point values"`, `"eligible for the welcome offer"` and `"spending is spread evenly"`.
  - `test_stale_card_still_calculates`: `today = date(2027, 7, 1)` → `freshness == "stale"`, and the year 2+ figures are unchanged.
- [ ] **Step 2: Run** `uv run pytest tests/calculator/test_calc_calculate.py -q`. Expected: `ImportError: calculate`.
- [ ] **Step 3: Implement** `calculate.py`:
  - Value each `EarnLine`/`OfferLine` with `point_values` (an `OfferLine` with `is_points=False` uses 1/1/1).
  - Build `BreakdownLine`s: earn has basis `card_term` in both years; intro and bonus are `card_term` in year 1 and 0 in year 2+; costs keep their basis.
  - Round each amount (R12), then sum.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): calculate() with ranges, breakdown and assumptions"`

---

### Task 7: Break-even

**Files:**
- Create: `src/ccva/calculator/break_even.py`, `tests/calculator/test_calc_break_even.py`
- Modify: `src/ccva/calculator/calculate.py` (fill `ValueResult.break_even`; add the zero-spend assumption)

**Interfaces:**
- Consumes: `annual_earn`, `cap_bend_points`, `cost_lines`, `perk_lines`, `point_values`.
- Produces: `break_even(card: CardRecord, profile: SpendingProfile) -> BreakEven`:
  - It is the monthly total *T* at which year 2+ net value is 0 for the profile's mix, at the low/mid/high point values, rounded to cents (`ROUND_HALF_UP`).
  - If the profile's total spend is 0, the mix is `{"everything_else": 1}`, and `calculate` adds an assumption containing `"no spending"`.

Algorithm (the tests don't pin it):

```text
net(T, level) = units(T·mix) × value[level] + perks[level] + fixed_costs − fx_fee_percent/100 × T × 12 × share_fx
points  = sorted({0} ∪ cap_bend_points(card, mix))
if net(0) ≥ 0: return 0
for each consecutive pair (a, b) in points: if net(b) ≥ 0 → solve the line through (a, net(a)), (b, net(b)) for 0
after the last point p: slope = net(p+1) − net(p); if slope ≤ 0 → None; else T = p − net(p)/slope
```

Here `fixed_costs` are the year 2+ fee, extra cards and interest (FX scales with *T*, so it's included in `net`).

- [ ] **Step 1: Write the failing tests**:
  - `test_sample_card_break_even`: `sample_card` with the DATA.md profile → `BreakEven(low=Decimal("900.00"), mid=Decimal("450.00"), high=Decimal("300.00"))`.
  - `test_no_fee_breaks_even_at_zero`: 1% card, no fee → 0 at every level.
  - `test_never_breaks_even`: everything_else 0%, fee 120 → `None` at every level.
  - `test_break_even_past_a_cap`:
    - grocery 4% monthly cap 100, after 1; fee 120; spend grocery only;
    - → `Decimal("700.00")`, because $48 is earned under the cap and the remaining $72 at 1% needs $600 more a month.
  - `test_break_even_capped_with_no_rate_after`: same card but `rate_after_cap` 0 → `None`.
  - `test_zero_spend_profile_uses_everything_else`: 1% card, fee 120, empty profile → `Decimal("1000.00")`; the `calculate` assumptions contain `"no spending"`.
  - `test_calculate_fills_break_even`: `calculate(sample_card, …).break_even.mid == Decimal("450.00")`.
- [ ] **Step 2: Run** `uv run pytest tests/calculator/test_calc_break_even.py -q`. Expected: `ModuleNotFoundError`.
- [ ] **Step 3: Implement** `break_even.py` with the algorithm above, and wire it into `calculate`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit**: `git commit -m "feat(calculator): exact break-even"`

---

### Task 8: Hand-worked cases for the 5 real cards

**Files:**
- Create: `tests/hand_checks/<card_id>.md`, one per card in `data/cards/`
- Create: `tests/calculator/test_calc_real_cards.py`

**Interfaces:**
- Consumes: `calculate`, `load_card`, and the fixtures `light_profile` / `heavy_profile`.
- Each Markdown file has a table per persona in the DATA.md hand-check style:
  - **rows:** every line, with the arithmetic written out;
  - **columns:** year 1 and year 2+, at low / mid / high;
  - **at the end:** totals and break-even.

- [ ] **Step 1: Work the 10 cases by hand** (2 personas × 5 cards) into the Markdown files. Use `today = 2026-12-11`, so every offer in the data is still open. Do this from the card files and the design rules only, **without running the calculator**.
- [ ] **Step 2: Recheck each case with a separate throwaway script** in the scratchpad, written from the design and not from `src/`. Fix any disagreement in the hand file before going on.
- [ ] **Step 3: Write the tests**: `test_real_card_hand_check`, parametrised over `(card_id, persona)`. Each asserts `year1`, `year2_plus` and `break_even` (low/mid/high) equal the Markdown totals, typed into a dict at the top of the test file.
- [ ] **Step 4: Run** `uv run pytest tests/calculator/test_calc_real_cards.py -q`. Expected: all 10 pass. If one fails, find out whether the hand case or the code is wrong (superpowers:systematic-debugging) before changing either.
- [ ] **Step 5: Commit**: `git commit -m "test(calculator): hand-checked cases for the 5 real cards"`

---

### Task 9: Docs and pull request

**Files:**
- Modify: `docs/PLAN.md`: Phase 2 interfaces gain `fee_waivers_met` and `additional_cards`; state that `value_without_perks` is year 2+.
- Modify: `README.md`: one short "Calculator" paragraph with a usage example, only if the README already lists modules.

- [ ] **Step 1: Update the docs**, then check that every name in them matches the code: `grep -n "fee_waivers_met\|additional_cards\|value_without_perks" docs/PLAN.md src/ccva/calculator/models.py`.
- [ ] **Step 2: Run** `uv run ruff check && uv run ruff format --check && uv run pytest -q`. Expected: everything passes.
- [ ] **Step 3: Commit**: `git commit -m "docs: record the calculator's final interface"`
- [ ] **Step 4: Ask the user before pushing.** Then push and open the PR "Phase 2: calculator", with a checklist of the PLAN Phase 2 acceptance criteria and links to the 5 hand-check files.
