# Phase 3 design: the value model

Status: draft for approval · 2026-12-11 · builds on [PLAN.md](../../PLAN.md) Phase 3, [DATA.md](../../DATA.md) and the Phase 2 calculator

## Intent

A **value model** is, for one card, the list of unknowns about a person that change what the card is worth to them. Each unknown is a **driver**: "monthly grocery spend", "would you use the DashPass membership?", "do you carry a balance?". Each driver has a question to ask and a plausible low / typical / high answer.

Why it matters: Phase 4 (question selection) values the card at each driver's low and high answer to find the question that could flip the verdict. The agent in Phase 5 asks the questions in the words written here. So the list must be **complete** (no driver missing, or Phase 4 never asks about it), **correct** (no invented driver, or the user is asked about a perk the card does not have) and **readable** (plain, card-specific questions).

## Approach (chosen: B)

| | Who builds the list of drivers | Who writes questions | Where ranges come from | Trade-off |
|---|---|---|---|---|
| A. Claude drafts it all (PLAN as written) | Claude | Claude | Claude | Shows the most AI, but Claude can invent or drop drivers, so validation does all the work; spending ranges would differ card to card for no reason. |
| **B. Code builds, Claude words** | Code, from the card record | Claude | One shared table (spend, balance); the card record (perk values, point values); Claude only guesses how likely a yes is for perks and fee waivers | **Chosen by Marzieh.** Complete and correct by construction; Claude is used where it adds value (plain-language, card-specific questions). |
| C. No Claude | Code | Fixed templates | Shared table | Free and fully predictable, but no AI in this phase and questions can't use card wording. |

## Goals

- `build_drivers(card)` derives the full driver list from a `CardRecord`, with no AI.
- `draft_value_model(card, client)` asks Claude for the questions (and yes-likelihoods), merges them into the code-built drivers, and validates the result.
- `validate_value_model(model, card)` checks a model against its card (all PLAN rules, plus the stricter ones below). It is the safety net for hand edits and for card files that change later.
- A script writes one JSON file per card into `data/value_models/`. A person reads the diff and commits it. The app only ever loads committed files: no API cost and the same result every time at run time.
- All 5 cards get a committed, validated value model.

## Non-goals

- No question selection, ranking or "value of information" (Phase 4).
- No changes to the calculator or to `CardRecord`.
- No Claude call at run time, in tests, or in CI.

## Anti-goals (a failure even if the code works)

- A driver that matches nothing in the card, or a card term with no driver.
- A test or CI run that needs the network or an API key.
- The API key appearing anywhere except `.env` (which git ignores).
- A paid API run started without Marzieh's explicit approval.

## Constraints

- Python 3.11+, Pydantic 2 with `frozen=True, extra="forbid"` like the rest of the project; money and ranges as `Decimal`.
- `ccva.value_model` may import `ccva.cards` (and `ccva.calculator` types if useful) but never the reverse.
- The Anthropic Python SDK (`anthropic`) is added as a project dependency (installed only into `.venv` with `uv add`). Model `claude-opus-5-5`, structured output from a Pydantic schema.
- The script reads the key from the environment; run it as `uv run --env-file .env python scripts/draft_value_models.py` so no extra package is needed to read `.env`.

## The design

### Package layout

`src/ccva/value_model/`:
- `models.py`: `Driver`, `Range`, `ValueModel`, `ValueModelError`.
- `ranges.py`: the shared table of spend and balance ranges, with a short note on how they were chosen.
- `build.py`: `build_drivers(card) -> list[Driver]` (questions blank) .
- `validate.py`: `validate_value_model(model, card) -> ValueModel`.
- `draft.py`: `draft_value_model(card, client) -> ValueModel` and the Claude prompt.
- `__init__.py`: exports the above plus `load_value_model(path, card)` and `load_all_value_models(folder, cards)`.

`scripts/draft_value_models.py`, `data/value_models/<card_id>.json`, tests in `tests/value_model/`.

### Data shapes

```python
Kind = Literal["spend_category", "foreign_spend", "carried_balance",
               "perk_use", "fee_waiver", "redemption_style", "additional_cards"]
Unit = Literal["dollars_per_month", "dollars", "chance", "cents_per_point", "cards"]

class Range:        low, typical, high: Decimal; unit: Unit   # low <= typical <= high
class Driver:       id: str; kind: Kind; ref: str | None; question: str; plausible_range: Range
class ValueModel:   card_id: str; card_last_verified: date; drivers: list[Driver]
class ValueModelError(ValueError)   # message names the card and the rule broken
```

### Which drivers a card gets (what `build_drivers` produces)

Each kind maps onto one field of the calculator's `SpendingProfile`, so Phase 4 can turn an answer straight into a profile.

| Kind | When | `id` | `ref` | Range (unit) | Feeds `SpendingProfile` |
|---|---|---|---|---|---|
| `spend_category` | every earn-rule category except `foreign_currency`, plus every chosen-category option | `spend:<category>` | the category | shared table (`dollars_per_month`) | `monthly_spend[category]` |
| `foreign_spend` | the card has an FX fee above 0 or a `foreign_currency` earn rule | `spend:foreign_currency` | `foreign_currency` | shared table (`dollars_per_month`) | `monthly_spend["foreign_currency"]` |
| `carried_balance` | always (every card has a purchase APR) | `carried_balance` | none | shared table (`dollars`) | `carried_balance` |
| `perk_use` | every perk with `requires_user_confirmation: true` | `perk:<id>` | the perk id | 0 / Claude's guess / 1 (`chance`) | `perks_used` |
| `fee_waiver` | every fee waiver | `waiver:<id>` | the waiver id | 0 / Claude's guess / 1 (`chance`) | `fee_waivers_met` |
| `redemption_style` | points cards only | `redemption_style` | none | the card's own point values low / mid / high (`cents_per_point`) | `redemption_style` |
| `additional_cards` | the card charges for extra cards (`additional_card` above 0) | `additional_cards` | none | 0 / 0 / 3 (`cards`) | `additional_cards` |

Drivers come out in this order: spend categories in card order (earn rules, then chosen options), foreign spend, balance, perks, waivers, redemption style, additional cards.

Two changes from PLAN.md (my calls, for Marzieh to check): `signup_bonus_reachable` is dropped (the calculator already decides whether a bonus is reached from the spending answers, so a separate question would double-count it), and `additional_cards` is added (three cards charge $50 per extra card and the calculator already uses it). `ref` becomes optional because balance, redemption style and extra cards point at no single ID. The builder updates PLAN.md Phase 3 to match.

### The shared range table (my call; Marzieh can change it)

Monthly spend for one cardholder, Canadian dollars. These are rough, round planning numbers, not statistics. Their only job is to tell Phase 4 how far each answer could plausibly swing; the user's real answers replace them.

| Category | Low | Typical | High |
|---|---|---|---|
| grocery | 200 | 600 | 1,500 |
| dining | 0 | 200 | 800 |
| gas | 0 | 200 | 600 |
| transit | 0 | 100 | 300 |
| travel | 0 | 150 | 1,000 |
| recurring_bills | 0 | 200 | 800 |
| drugstore | 0 | 50 | 300 |
| entertainment | 0 | 100 | 400 |
| streaming | 0 | 30 | 100 |
| foreign_currency | 0 | 100 | 1,000 |
| other (spending that fits no category above) | 200 | 800 | 3,000 |
| carried balance (dollars, not monthly) | 0 | 0 | 5,000 |

**The `everything_else` driver is worked out per card (my call, from the builder check).** The calculator puts spending in any category a card has no earn rule for into `everything_else`. So on RBC Avion, which lists only travel, "everything else" includes groceries, dining, gas and bills; on RBC Cash Back Preferred it covers little. The card's `everything_else` range is therefore the row-by-row sum of the **other** row plus every category row the card has no driver for (`foreign_currency` is never folded in, because every card that is affected by it gets its own foreign-spend driver). Low is the sum of the lows, typical the sum of the typicals, high the sum of the highs. This keeps the same typical person, about $2,430 a month before foreign spend, on every card, so cards can be compared. Example, RBC Avion: low 200+200 = 400, typical 2,430 − 150 (travel) = 2,280, high 8,800 − 1,000 = 7,800. The Claude prompt is told which categories the driver covers, so its question can say "everything except travel".

The table lives in `ranges.py` as code (typed, reviewed in diffs) with this note as its docstring.

### What Claude does (`draft_value_model`)

1. Code calls `build_drivers(card)`.
2. One Claude call per card. The prompt gives the card record (JSON) and the list of drivers (id, kind, ref, range) and asks for, per driver: a question, and for `perk_use` and `fee_waiver` drivers only, `typical_chance` (0 to 1: how likely a typical Canadian cardholder of this card says yes).
3. Claude answers in a fixed structure via structured output: `list[{driver_id, question, typical_chance | null}]`, schema generated from a Pydantic model.
4. Code merges the answers into the drivers, then runs `validate_value_model`. Any problem raises `ValueModelError`; nothing is written.

Question style the prompt asks for: one plain question per driver, second person ("you"), under 200 characters, ending in "?", using the card's own wording where it helps (for example what counts as "grocery" for this issuer), asking for a monthly average for spending, and no invented numbers or terms that are not in the card record.

Request settings: `claude-opus-5-5`, effort `low` (a short wording task), server-side refusal fallbacks enabled (`fallbacks: "default"`), which the Claude API guidance recommends by default for this model. `draft_value_model` takes the client as a parameter, so tests pass a fake client that returns canned answers with no network.

### Validation rules (`validate_value_model`)

PLAN.md's rules, made exact for B:

1. `card_id` and `card_last_verified` match the card. A re-verified card makes its model stale.
2. The drivers' (`id`, `kind`, `ref`) set equals exactly what `build_drivers(card)` gives: nothing missing, nothing extra. This covers "every ref exists", "every category, chosen option, confirm-perk and waiver has a driver" and "no ref repeats" in one check, and the error names each missing or unexpected driver.
3. Each driver's unit is the one its kind requires (table above).
4. Ranges are ordered (`low <= typical <= high`) and in bounds: `dollars_per_month` 0–20,000; `dollars` 0–50,000; `chance` exactly 0 and 1 at the ends with typical between; `cents_per_point` equal to the card's point values; `cards` 0–10.
5. Spend and balance ranges equal the shared table, and the `everything_else` range equals its per-card sum (so a hand edit can't drift from it silently).
6. Every question is non-empty, at most 200 characters, and ends with "?".

### The script

`uv run --env-file .env python scripts/draft_value_models.py [--card ID] [--force]`

- By default it drafts only cards whose model file is missing or stale; `--card` picks one card; `--force` redrafts even a current one.
- It prints each card's token use and stops with a clear message if the key is missing.
- It writes pretty-printed JSON (2-space indent, keys in schema order, trailing newline) so diffs are easy to review.
- Running it costs money. The first real run happens only after Marzieh approves it; my estimate is well under $1 for all 5 cards, and the script's printed token use is the real figure.

### Tests (all offline)

- `build_drivers`: the exact expected driver ids for each of the 5 real cards, listed by hand from the card files, and each card's `everything_else` range worked by hand. Plus small synthetic cards: a chosen-category card, a card with no FX fee and no foreign earn (no foreign driver), a cash-back card (no redemption style), a card with a free extra card (no `additional_cards` driver).
- `validate_value_model` rejects hand-made bad models, one test each: unknown category, invented perk, missing driver, extra driver, repeated ref, out-of-range spend, chance above 1, wrong point values, wrong unit for the kind, a spend range that differs from the table, a bad question (empty / too long / no "?"), stale `card_last_verified`, wrong `card_id`.
- `draft_value_model` with a fake client: a good answer gives a valid model; an answer missing a driver, with an extra driver, or with `typical_chance` 1.5 raises `ValueModelError`.
- The committed files: all 5 load with `load_all_value_models` and pass validation against the current cards. This is what catches a card re-verified without a new model, in CI.

## Left to the builder

- The exact prompt text, within the style rules above.
- The SDK calls for structured output and fallbacks, taken from the current Anthropic SDK documentation, not from memory.
- How `load_all_value_models` reports a missing file (error naming the card is enough).
- Updating PLAN.md Phase 3 (kinds, optional `ref`, approach B) in the same branch.
