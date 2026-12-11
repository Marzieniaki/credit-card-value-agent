# Phase 2 design: the calculator

Status: draft for approval · 2026-12-11 · builds on [PLAN.md](../../PLAN.md) Phase 2 and [DATA.md](../../DATA.md)

## Intent

The calculator turns **one card record** and **one person's spending** into the card's dollar value for that person. Every later phase depends on its numbers:

- question selection (Phase 4) uses them to find the question that could flip the verdict;
- the agent's `calculate` tool (Phase 5) *is* the calculator;
- the evaluation (Phase 7) checks final answers against the hand-worked calculator cases.

So it must be **exact and explainable**. It must be exact to the cent, and every number must be traceable to a card term, a user answer or a labelled assumption.

## Goals

- A pure function `calculate(card, profile, today) -> ValueResult`. Pure means no files, no network, no clock (`today` is passed in) and no randomness.
- It covers every rule in PLAN.md Phase 2: caps, shared caps, chosen categories, bonus parts, intro rates (`replaces` and `adds`), point values, fees with waivers and extra cards, the FX fee, interest and perks.
- Year 1 and year 2+ are shown separately, each as a low / mid / high range, with a breakdown line for every item.
- The break-even point is given in the user's own spending mix.

## Non-goals

- No AI. It never calls Claude.
- No questions to the user. It values whatever profile it is given; deciding what to ask is Phase 4.
- No partial years, cards opened mid-year or month-by-month spending patterns (PLAN "Future work").
- No comparison with another card.
- No changes to the card format (`CardRecord`).

## Anti-goals (a failure even if the code works)

- Any total that doesn't equal the sum of its breakdown lines.
- Rounding drift. Money is `decimal.Decimal` throughout, never `float`.
- Any value that comes from nowhere. Every line has a `basis`, and every simplification appears in `assumptions`.
- Quietly overstating value. Where the data allows a choice, take the conservative reading and say so.

## Constraints

- Python 3.11+, Pydantic models (frozen, `extra="forbid"`), like `ccva.cards`.
- The package may import only `ccva.cards`, the standard library and Pydantic. A test enforces this, because PLAN requires that the calculator imports nothing from the agent or web code.
- Tests are written first (TDD): each one fails before the code exists and passes after it.

## Approaches considered

1. **Annual totals with simple rules (chosen).** Compute each item from the yearly spend, applying caps per month or per year as the cap says, and the timing rules below. *Pro:* short, readable, matches the hand calculations line for line. *Con:* it can't model uneven spending; that is a non-goal.
2. **Month-by-month simulation.** Simulate 12 (or 24) months of spending and apply every rule in each month. *Pro:* handles timing naturally. *Con:* 2–3 times more code, harder to hand-check, and its extra precision depends on spending patterns we don't ask about.
3. **One generic rule engine.** Turn every rule into a common format and evaluate it in a loop. *Con:* clever but hard for a beginner to read, and no more correct.

**Approach 1 was chosen** because the plan's acceptance tests are hand calculations, and approach 1 mirrors them directly.

## Decisions agreed with the project owner (2026-12-11)

1. **Even spending.** The profile gives a monthly average, and every month of the year has that spending.
2. **The profile also records** which fee waivers the user meets and how many extra cards they want.
3. **Foreign-currency purchases** earn the card's `foreign_currency` rate if it has one, otherwise its `everything_else` rate. The card's FX fee is charged on them.
4. **Ranges:** points are valued at the card's low / mid / high cents per point, and perks at low / midpoint / high of `value_if_used`. If the user states a redemption style, that one point value is used for all three.
5. **Wealthsimple's free first month** isn't in the card format, so it is listed as an assumption (year 1 overstates the fee by $20).
6. **Hand-worked cases** are stored as readable Markdown tables next to the tests.

## Design

### Package layout

`src/ccva/calculator/`. Its public names are exported from `ccva.calculator`: `SpendingProfile`, `calculate`, `ValueResult`, `MoneyRange`, `BreakdownLine`, `BreakEven`. How the code is split into internal modules is left to the builder.

### Input: `SpendingProfile`

| Field | Type | Meaning |
|---|---|---|
| `monthly_spend` | `dict[Category, Decimal ≥ 0]` | Average monthly spend per category. Missing categories mean $0. Foreign-currency purchases go **only** under `foreign_currency`; don't count them again under `travel`, for example |
| `carried_balance` | `Decimal ≥ 0` | Average balance carried from month to month; `0` if paid in full |
| `perks_used` | `frozenset[str]` | IDs of perks the user says they would use |
| `fee_waivers_met` | `frozenset[str]` | IDs of fee waivers the user meets |
| `additional_cards` | `int ≥ 0` | Number of extra cardholders |
| `redemption_style` | `"low" \| "mid" \| "high" \| None` | `None` means unknown |

Unknown perk or waiver IDs (not on this card) are ignored, so one profile can be reused across cards.

### Output: `ValueResult`

- `year1: MoneyRange`, `year2_plus: MoneyRange`. `MoneyRange` holds `low`, `mid`, `high` as `Decimal`, rounded to cents.
- `lines: list[BreakdownLine]`. Each line has `label`, `kind`, `year1: MoneyRange`, `year2_plus: MoneyRange`, `basis` and `note`.
  - `kind` is one of: `earn`, `intro`, `bonus`, `perk`, `fee`, `fx_fee`, `interest`.
  - `basis` is one of: `card_term`, `user_given`, `assumption`.
  - `note` is a plain-language explanation, such as "Bonus not reached: $1,200 of spending in 3 months is below the $3,000 required".
- `break_even: BreakEven`, with `low`, `mid`, `high`. Each is the monthly spend, or `None` if never reached.
- `value_without_perks: MoneyRange`: **year 2+** net value with every perk line removed. This is my call: year 2+ is the ongoing value that the Phase 4 verdict uses.
- `assumptions: list[str]` and `freshness` (from `ccva.cards.freshness(card, today)`).

Signs: rewards are positive; fees, the FX fee and interest are negative. Each total is the **sum of its rounded lines**, so the table always adds up.

### Rules

Below, *S(c)* is the monthly spend in category *c*, and "points" means points or dollars depending on the card. A percent rate earns `spend × rate / 100` dollars.

**1. Which rule applies to a category.**
- Use the category's own earn rule if it has one.
- Otherwise, if the category is picked under `chosen_categories` (step 4), use that rate.
- Otherwise use the `everything_else` rule. `foreign_currency` with no rule of its own also falls back to `everything_else` (decision 3).

**2. Caps on a single rule.**
- A monthly cap applies to `S(c)` each month, then times 12.
- An annual cap applies to `12 × S(c)`.
- Spending above the cap earns `rate_after_cap`.

**3. Shared caps.**
- The combined spend of the listed categories is capped (per month or per year, as stated).
- Under even spending, the capped amount is split **in proportion to each category's spend**, and each part earns its own rule's rate.
- Spending above the cap earns `rate_after_cap`.

**4. Chosen categories.**
- For each option, compute the *gain*: what it earns at the chosen rate (with the choice's cap) minus what it earns at the fallback rule.
- Pick the `choose` options with the largest gain. Ties go to the order in `options`.
- An option with zero gain may still be picked; it changes nothing.

**5. Point values.**
- Points × cents_per_point ÷ 100, at low / mid / high. If the user states a redemption style, that value is used for all three (decision 4).
- Cash-back cards have one value, so low = mid = high.

**6. Sign-up bonus parts (year 1 only).**
- A part is **left out with a note** if its `offer_ends` is before `today`.
- "Total monthly spend" means all categories added together, including `foreign_currency`.
- `once`: earned if total monthly spend × `window_months` ≥ `min_spend`. If `min_spend` is 0, it is earned only if total spend is above $0 ("on your first purchase").
- `each_month`: amount × `window_months` if total monthly spend ≥ `min_spend`, otherwise 0.
- A note always says whether the part was reached and why.
- An assumption is added: "assumes you are eligible for the welcome offer (for example, a new customer)".

**7. Intro rates (year 1 only).**
- Left out if `offer_ends` is before `today`.
- The share of the year is `weeks / 52`, or `months / 12`.
- The intro spend is the covered categories' annual spend × that share. It is capped at `spend_cap`, and a cap is split in proportion to each category's spend.
- `adds`: extra = intro spend × intro rate.
- `replaces`: extra = intro spend × (intro rate − the category's normal rate before any cap).
- That spend still counts toward the normal caps. This simplification is listed as an assumption only when the card also has caps on those categories.
- An eligibility assumption is added, as for bonuses.

**8. Card fee.**
- Primary fee per year = `amount × periods`, where periods are 1 (annual) or 12 (monthly).
- Waivers: the user may meet several. The largest `waived_amount` among them applies, since waivers are alternatives. Its yearly value is `waived_amount × periods`, and it never exceeds the fee.
- Waivers reduce the **primary** fee only.
- Extra cards = `additional_card × periods × additional_cards`.
- `first_year_waived` sets the year 1 **primary** fee to $0. Extra-card fees are still charged, and this conservative reading is listed as an assumption whenever `additional_cards > 0`.
- Wealthsimple's free first month appears as an assumption (decision 5).

**9. FX fee.** `12 × S(foreign_currency) × fx_fee_percent / 100`, in both years.

**10. Interest.** `carried_balance × purchase_apr / 100` per year, in both years, with basis `user_given`. It can make the total negative; that's expected.

**11. Perks.**
- A perk counts if `requires_user_confirmation` is false, or if its ID is in `perks_used`.
- Its value is low / (low+high)/2 / high (decision 4), with basis `assumption`, in both years.

**12. Rounding.** All maths is exact `Decimal`. Each line is rounded to cents with `ROUND_HALF_UP`, and totals are sums of rounded lines.

### Break-even

This is the monthly spend at which **year 2+** net value is zero, keeping the user's spending mix (each category's share of total spend) and holding everything else fixed: perks, fees and interest.

- **The maths:** year 2+ net value is a *piecewise linear* function of total monthly spend *T*. It is made of straight lines that bend only where a cap is reached.
- **Method:**
  - Find the *T* values where each cap starts to bind (the bend points).
  - Evaluate the net value at 0 and at each bend point.
  - Find the first stretch where the value turns from negative to ≥ 0, and solve that straight line exactly.
- **Results:**
  - If the net value is already ≥ 0 at *T* = 0, the break-even point is $0.
  - If the net value is still negative after the last bend and the line slopes down or is flat, the result is `None` ("never breaks even").
  - The result is rounded to cents.
- **No spending at all:** if the profile's total spend is $0, there's no mix to keep, so use 100% `everything_else` and add an assumption.

`break_even.low` / `.mid` / `.high` are computed with the **low / mid / high point values**. Cheaper points need more spending, so `low` is usually the **largest** amount. The sample card in DATA.md gives $900.00 / $450.00 / $300.00 a month (0.5¢ / 1¢ / 1.5¢ per point); DATA.md quotes the mid value, $450.

### Hand-worked cases

**Fixed spending profiles (personas).** The same two personas are used for every card, and Phase 7 reuses them:

| Category (monthly) | Light spender | Heavy spender |
|---|---|---|
| grocery | 300 | 1,200 |
| dining | 100 | 500 |
| gas | 100 | 300 |
| transit | 0 | 100 |
| travel | 0 | 400 |
| recurring_bills | 100 | 300 |
| drugstore | 0 | 100 |
| entertainment | 0 | 100 |
| streaming | 20 | 50 |
| foreign_currency | 0 | 300 |
| everything_else | 380 | 1,500 |
| **Total** | **1,000** | **4,850** |

Both personas pay in full (balance $0), use no perks, meet no fee waivers, have no extra cards, and have unknown redemption style. Each card also gets the plan's edge cases: zero spend; spend exactly at a cap and $1 over; a balance large enough to make the value negative.

**Where they're stored.** `tests/hand_checks/<card_id>.md`, one readable table per case, worked line by line like DATA.md's example. The expected totals are copied into the tests.

**How they're worked.** The hand figures are computed **independently** of the calculator: by hand, then rechecked with a separate throwaway script. Any disagreement is investigated before a test is fixed in place.

### Testing order (TDD)

1. The DATA.md sample card first: year 1 $220 / $560 / $900, year 2+ $120 / $360 / $600, break-even $450 a month.
2. One small test per rule above (1–12), using small made-up cards.
3. The PLAN edge cases.
4. The 10 real-card persona cases (2 personas × 5 cards).
5. The import-boundary test.

## Left to the builder

- The internal module split and private helper names.
- Exact wording of notes, labels and assumption sentences, which must stay plain language.
- Whether `BreakdownLine` lists one line per earn rule or one per category (one per earn rule, as PLAN says, is preferred).

## Known limitations (documented, accepted)

- **CIBC's $80,000 limit** counts all purchases; our shared cap counts only its categories (noted in the card file).
- **Spending is assumed even:** no seasonal or one-off big purchases.
- **The `replaces` intro rate** ignores interaction with caps.
- **First-year rebate** covers the primary card only, even where a bank rebates extra cards too (CIBC).
- **Wealthsimple's free first month** is not modelled.
- **Time-limited perks**, such as DashPass free for 12 months, count in both years, because `value_if_used` is a yearly value with no duration in the card format. Year 2+ is overstated only if the user opts in to such a perk. Each counted perk gets an assumption: "perk values assume it is available every year". A perk duration field is future work.
