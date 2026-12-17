# Phase 4 design: question selection

Status: draft for approval · 2026-12-16 · builds on [PLAN.md](../../PLAN.md) Phase 4, the Phase 2 calculator and the Phase 3 value model

## Intent

Given one card, its value model and the answers so far, decide **the next question to ask, or that it is time to stop**. The point of the project is a verdict ("is this card worth it for me?") after as few questions as possible, so each question must be the one most likely to settle the verdict.

Phase 5's agent calls this after every answer. It never chooses questions itself: it asks the driver this code returns, in the wording from the value model, and stops when this code says stop.

## Goals

- `net_value_range(card, model, answers, today)`: the card's year 2+ net value with every unknown spread across its plausible range (worst case to best case).
- `decide(card, model, answers, asked, today)`: either the next driver to ask, or a stop with the verdict and the range.
- Exactly the algorithm in PLAN.md Phase 4 (steps 1–5), with the details below pinned down.
- The same inputs give the same figures as the calculator, and the same decision every time.

## Non-goals

- No question wording, no conversation, no Claude call (Phase 5).
- No year 1 verdict: the verdict is about year 2+, as in PLAN.md (the welcome offer is reported by the calculator, not used to decide).
- No comparison between cards.
- No change to the calculator or the value model files.

## Anti-goals (a failure even if the code works)

- A clear verdict that a worse combination of the remaining unknowns would overturn.
- Asking a question whose answer cannot change the verdict while one that can is available.
- Asking the same driver twice, or asking past the cap of 8.
- Figures that differ from what `calculate()` gives for the same answers.

## Approaches

| | How worst and best case are found | Cost per decision | Trade-off |
|---|---|---|---|
| **A. Each driver on its own (chosen by Marzieh)** | For each unknown driver, run the calculator with it at its low and its high end (others typical) to learn which end is bad and which is good; worst = all bad ends, best = all good ends | about 2 runs per driver: ~15 ms | Exact as long as no driver's direction depends on another's answer. True for all 5 cards today (checked: foreign spend lowers value at every redemption style). A test compares it with B on all 5 cards, so a future card that breaks this fails a test instead of giving a wrong verdict. |
| B. Every combination | Run the calculator for every mix of low and high ends | up to 4,096 runs (12 drivers): ~2 s | Always exact, but too slow for a chat. **Used in tests as the referee.** |
| C. A, repeated until stable | Re-check each driver's direction with the others at their bad ends, repeat | more runs, more code | Handles most flips but still not guaranteed, and harder to explain and test. |

## Decisions already made with Marzieh

- **Superseded in Phase 5 (final review, option A):** the worst case now counts perks at their lowest value and the best case at their highest (calculator `low` / `high`), the typical case at the midpoint; see the agent design. Original text: **Perks count at their midpoint value.** The card file gives each perk a value range (DashPass $0–$120). No question narrows that, so for every figure here a used perk counts at its midpoint; the final explanation (Phase 5) shows the perk's range. In calculator terms: always use `year2_plus.mid`. Every evaluation sets `redemption_style` (from the driver), so points are valued at that level and `mid` differs from `low`/`high` only through perk values.
- **Approach A**, with B as the test referee.

## The design

### Package

`src/ccva/questions/` (`ccva.questions`), importing `ccva.cards`, `ccva.calculator` and `ccva.value_model`; nothing imports it back. Pure functions: no files, no network, no clock (`today` is passed in, because `calculate()` needs it).

### Answers

```python
class Answers:  # Pydantic, frozen, extra="forbid"
    known: dict[str, Decimal]  # driver id -> the answer, in the driver's unit
    dont_know: frozenset[str]  # driver ids answered "I don't know"
```

- Spend and balance: dollars. A real answer may be outside the plausible range (someone can spend $3,000 on groceries); it only has to be within the value model's bounds (spend 0–20,000 a month, balance 0–50,000).
- Yes/no drivers (`perk_use`, `fee_waiver`): `1` for yes, `0` for no.
- `redemption_style`: the cents-per-point value of the chosen level, so it must equal the driver's low, typical or high value (= the card's low / mid / high point value).
- `additional_cards`: a whole number 0–10.
- A driver id must exist in the model, and cannot be both known and "don't know".
- `check_answers(model, answers)` raises `AnswerError` (a `ValueError`) on any of the above, naming the driver.

A "don't know" driver stays **unknown**: it keeps its plausible range, counts in the worst/best case, and is never asked again. Phase 5 reports it as an assumption.

### From values to a calculator profile

`profile_for(model, values: dict[str, Decimal]) -> SpendingProfile`, where `values` has a value for every driver:
- spend drivers → `monthly_spend[ref]`; balance → `carried_balance`;
- yes/no drivers with value 1 → `perks_used` / `fee_waivers_met`;
- `redemption_style` → the level whose cents value it equals (`low` / `mid` / `high`);
- `additional_cards` → the integer.

`value_at(card, model, values, today) -> Decimal` = `calculate(card, profile_for(...), today).year2_plus.mid`.

**Yes/no drivers at "typical".** Their typical value is a chance (for example 0.4), which a profile cannot hold. When any yes/no driver is at a fractional value, `value_at` returns the **expected value**: it enumerates every yes/no combination of those drivers, runs the calculator for each, and weights each result by its probability (chances treated as independent). This is exact even for Wealthsimple, where meeting either fee waiver removes the whole fee (so the two do not add up). At most 3 yes/no drivers on any card today, so at most 8 runs per evaluation. Results are rounded to cents once, at the end.

### Worst and best case (`net_value_range`)

1. Fixed values: every known answer.
2. For each unknown driver (not answered, or "don't know"), with all other unknowns at typical: `v_low = value_at(driver at low)`, `v_high = value_at(driver at high)`. Its **bad end** is the one with the smaller value (low on a tie); its **good end** the other.
3. Worst = `value_at(every unknown at its bad end)`; best = `value_at(every unknown at its good end)`. Ends are 0 or 1 for yes/no drivers, so no expected value is needed here.
4. Returns `MoneyRange(low=worst, mid=value_at(every unknown at typical), high=best)`.

With no unknowns left, low = mid = high = the calculator's `year2_plus.mid` for those answers.

### Deciding (`decide`)

```python
class Decision:  # Pydantic, frozen
    status: Literal["ask", "worth_it", "not_worth_it", "depends"]
    driver: Driver | None  # set only when status == "ask"
    value_range: MoneyRange  # net_value_range at this point
```

`decide(card, model, answers, asked: int, today) -> Decision`, following PLAN.md:

1. Compute `net_value_range`.
2. **Clear verdict:** worst > 0 → `worth_it`; best ≤ 0 → `not_worth_it` (a card that at best breaks even is not worth getting). Stop.
3. **Cap:** `asked >= 8` → `depends`. Stop. (`asked` counts every question asked, "don't know" included.)
4. **No one left to ask** (every driver known or "don't know") → `depends`. Stop.
5. Otherwise, for each **askable** driver (unknown and not "don't know"): its **swing** = `|v_high − v_low|` from step 2 of the range. It **crosses break-even** if `v_low` and `v_high` lie on different sides of zero (one ≤ 0, the other > 0).
6. Ask the crossing driver with the largest swing; if none crosses on its own, the driver with the largest swing. Ties go to the driver that comes first in the value model.

`next_question(card, model, answers, asked, today) -> Driver | None` is kept from PLAN.md as `decide(...).driver`.

`today` is added to PLAN.md's signatures because `calculate()` needs it; PLAN.md is updated to match.

## Tests (all offline)

Real cards and their committed value models, plus small synthetic cards where a case needs one:

- **One driver decides:** a card and answers where only one driver's range crosses zero → that driver is asked first.
- **Clear before any question:** a synthetic card (on every real card the unknown balance makes the worst case negative, so `carried_balance` is asked first) whose worst case is above zero (or best case at or below zero) with no answers → `worth_it` (or `not_worth_it`), no question.
- **Cap:** a loop that answers "don't know" to whatever is asked on the 12-driver Preferred card stops with `depends` after exactly 8 questions, never repeating a driver.
- **"Don't know" is never asked again** and stays in the range.
- **Matches the calculator:** with every driver answered, `net_value_range` low = mid = high = `calculate(...).year2_plus.mid` for all 5 cards. Avion worked by hand: with every spend at typical, points at 1 cent and both perks answered "no", $158.10 (travel $22.50 + everything else $285.60 − $120 fee − $30 FX fee); with the perks left at their typical chances instead, the expected value $192.23 (158.10 + 0.4 × $60 DashPass midpoint + 0.45 × $22.50 Petro-Canada midpoint = 192.225, rounded half away from zero).
- **Referee:** for all 5 cards, at no answers and at two partial-answer states, approach A's worst and best equal approach B's (every combination of ends), to the cent.
- **Expected value:** Wealthsimple with both waivers at chance 0.5 equals the hand-computed weighted average of the four combinations.
- **Swing and ties:** a synthetic case where two drivers have the same swing → the earlier one is asked.
- **Answer checks:** unknown driver id, both known and "don't know", spend above 20,000, a yes/no value of 0.5, a redemption value that is not one of the card's three, a fractional number of extra cards → `AnswerError`.

## What the builder check confirmed

A reviewer prototyped approach A against the referee B: worst and best agree to the cent on all 5 cards with no answers and on 100 random partial-answer states (including answers far outside the plausible ranges). B takes about 2.7 s on the 12-driver card, confirming it is too slow for the app. In 15 simulated conversations (typical, high and low spender on each card) every one ended in 2 to 6 questions with a clear verdict, except the low spender on RBC Cash Back Preferred, which ends with "depends" after 8. `carried_balance` is always asked first, because $5,000 of unpaid balance costs about $1,100 a year. A driver whose swing is zero (Wealthsimple foreign spend, the Preferred travel pass) is never asked while the verdict is open.

## Left to the builder

- Internal helper names and how the runs are organised, within the signatures above.
- Whether to cache calculator results within one `decide` call.
- Updating PLAN.md Phase 4 (signatures with `today`, `Decision`, `decide`) in the same branch.
