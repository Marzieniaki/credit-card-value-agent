# Card Data

Each credit card is one JSON file in `data/cards/<card_id>.json`. The record is the **only** source of truth about a card. The agent may not state any card fact that is not in it.

All money is in **Canadian dollars (CAD)**. All rates are **per year** unless the field name says otherwise.

## Record schema

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | string, `snake_case` | yes | Unique ID, also the file name |
| `name` | string | yes | Card name as the issuer writes it |
| `issuer` | string | yes | Bank or company that issues the card |
| `network` | `"visa"`, `"mastercard"`, `"amex"` | yes | Payment network |
| `reward_type` | `"cash_back"` or `"points"` | yes | How rewards are paid |
| `last_verified` | date, `YYYY-MM-DD` | yes | Date a person last checked every field against the sources |
| `sources` | list of `{url, retrieved}` | yes, at least 1 | Public issuer pages used; `retrieved` is a date |
| `card_fee` | object | yes | See below |
| `earn_rules` | list of objects | yes, at least 1 | See below; must include exactly one `"everything_else"` rule |
| `shared_caps` | list of objects | yes (may be empty) | Caps shared by several categories. See below |
| `chosen_categories` | list of objects | yes (may be empty) | Rates on categories the cardholder picks. See below |
| `intro_rates` | list of objects | yes (may be empty) | Higher rates for a limited time. See below |
| `points_program` | object | only if `reward_type` is `"points"` | See below |
| `signup_bonuses` | list of objects | yes (may be empty) | Parts of the welcome offer. See below |
| `perks` | list of objects | yes (may be empty) | See below |
| `fees` | object | yes | Foreign transaction fee and interest rates |
| `notes` | string | no | Plain-language caveats copied or summarized from the terms |

### `card_fee`

| Field | Type | Meaning |
|---|---|---|
| `amount` | number ≥ 0 | Fee for the main cardholder, charged once per `period` |
| `period` | `"annual"` or `"monthly"` | How often the fee is charged |
| `additional_card` | number ≥ 0 | Fee per extra cardholder, charged once per `period` |
| `first_year_waived` | boolean | `true` if the fee is waived in year 1 |
| `waivers` | list of objects (may be empty) | Conditions that remove some or all of the fee. See below |

**`waivers[]`.** A waiver depends on the user, for example "at least $100,000 in assets with the bank" or "you hold the bank's premium chequing account". The agent asks the user whether they meet it.

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Unique within the card |
| `condition` | string | The condition, in plain language, as the terms state it |
| `waived_amount` | number > 0 | How much of the fee is removed, per `period`; at most `amount` (equal to `amount` for a full waiver) |

### `earn_rules[]`

| Field | Type | Meaning |
|---|---|---|
| `category` | one of the categories below | Spending category this rule covers |
| `rate` | number | Points per dollar, or percent cash back |
| `rate_unit` | `"points_per_dollar"` or `"percent"` | Unit of `rate`; must match `reward_type` |
| `cap` | object or `null` | `{ "amount": number, "period": "monthly" \| "annual" }`: spending limit at this rate |
| `rate_after_cap` | number or `null` | Rate once the cap is reached; required when `cap` is set |

**Allowed categories:** `grocery`, `dining`, `gas`, `transit`, `travel`, `recurring_bills`, `drugstore`, `entertainment`, `streaming`, `foreign_currency`, `everything_else`.

### `shared_caps[]`

One spending limit that several categories count toward together. For example, "5 % on groceries and bills, on up to $25,000 of combined spending a year".

| Field | Type | Meaning |
|---|---|---|
| `categories` | list of 2 or more categories | Categories that share the cap; each must have an earn rule with `cap: null` |
| `amount` | number > 0 | Combined spending limit |
| `period` | `"monthly"` or `"annual"` | Period of the limit |
| `rate_after_cap` | number | Rate on these categories once the combined limit is reached |

### `chosen_categories[]`

A rate on categories the cardholder picks from a list. For example, "2 % on 2 categories you choose".

| Field | Type | Meaning |
|---|---|---|
| `choose` | integer > 0 | How many categories the cardholder picks |
| `options` | list of categories | The categories they can pick from; not `everything_else`, and none with its own earn rule |
| `rate` | number | Rate on each chosen category |
| `rate_unit` | `"points_per_dollar"` or `"percent"` | Must match `reward_type` |
| `cap` | object or `null` | Spending limit on each chosen category, as in `earn_rules` |
| `rate_after_cap` | number or `null` | Rate once the cap is reached; required when `cap` is set |

The calculator picks the options that earn the user the most, given their spending.

### `intro_rates[]`

A higher rate for a limited time after the account opens. For example, "5 % on everything for your first 5 weeks", or "5 % extra on your first $2,000 of spending in 6 months". It counts only in **year 1**.

| Field | Type | Meaning |
|---|---|---|
| `categories` | `"all"` or a list of categories | Purchases the intro rate applies to |
| `rate` | number | The intro rate; see `stacking` |
| `rate_unit` | `"points_per_dollar"` or `"percent"` | Must match `reward_type` |
| `stacking` | `"replaces"` or `"adds"` | `"replaces"`: `rate` is the whole rate, replacing the normal one. `"adds"`: `rate` is paid on top of the normal rate (offers worded "extra" or "additional") |
| `duration` | `{ "value": integer > 0, "unit": "weeks" \| "months" }` | How long the intro rate lasts, as the terms state it |
| `spend_cap` | number > 0 or `null` | Total spending that earns the intro rate, if limited |
| `offer_ends` | date or `null` | Last day to apply for the offer, if published |

### `points_program` (points cards only)

| Field | Type | Meaning |
|---|---|---|
| `name` | string | Program name |
| `cents_per_point` | `{low, mid, high}` | Our assumed value of one point, in cents. This is an **assumption**, not a card term |
| `valuation_basis` | string | How the three values were chosen (for example, "low = statement credit; high = transfer to airline partners") |

### `signup_bonuses[]`

A welcome offer can have several parts, each with its own condition. For example, "15,000 points on your first purchase, plus 30,000 points when you spend $3,000 in 4 months" is two parts.

| Field | Type | Meaning |
|---|---|---|
| `amount` | number > 0 | Bonus size, in points or dollars |
| `unit` | `"points"` or `"dollars"` | Unit of `amount` |
| `min_spend` | number ≥ 0 | Spending needed to earn this part; `0` means any purchase |
| `window_months` | integer > 0 | Months allowed to reach `min_spend`; for `"each_month"`, the number of months the offer runs |
| `frequency` | `"once"` or `"each_month"` | `"once"`: paid once when `min_spend` is reached. `"each_month"`: paid for every month in which spending reaches `min_spend` |
| `offer_ends` | date or `null` | Last day to apply for the offer, if published |

Each part is earned separately, and all of them count only in **year 1**.

### `perks[]`

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Unique within the card |
| `name` | string | Perk name from the terms |
| `description` | string | Short summary of the terms |
| `value_if_used` | `{low, high}` | Our assumed yearly CAD value if the user actually uses it. This is an **assumption** |
| `requires_user_confirmation` | boolean | If `true`, the perk counts only when the user says they would use it |

### `fees`

| Field | Type | Meaning |
|---|---|---|
| `fx_fee_percent` | number | Fee on purchases in foreign currency (for example, 2.5) |
| `purchase_apr` | number | Interest rate on purchases, percent per year |
| `cash_advance_apr` | number | Interest rate on cash advances, percent per year |

## Validation rules

Code checks every record when it loads (in tests and at app start). A record that fails any rule is **rejected**: the app will not use it.

1. All required fields are present, with the right types. Unknown fields are rejected, so typos cannot hide data.
2. `id` matches the file name and is unique across all cards.
3. `earn_rules` uses only the allowed categories, each category at most once, and exactly one `everything_else` rule.
4. `rate_unit` matches `reward_type`: `points_per_dollar` for points cards, `percent` for cash-back cards.
5. Range checks: points rates 0–20 per dollar; cash-back rates 0–10 % (this includes chosen-category rates and every `rate_after_cap`); intro rates may go to twice these limits (40 points per dollar, 20 %), because real welcome offers such as "15 % extra" exceed the normal ones; `fx_fee_percent` 0–5; APRs 0–40; fees 0–2,000 **a year** (a monthly fee times 12).
6. `cap.amount` > 0 and `rate_after_cap` is set when there is a cap.
7. `low ≤ mid ≤ high` for `cents_per_point`; `low ≤ high` for every perk value; all values ≥ 0.
8. `points_program` is present only for points cards; a `signup_bonuses[].unit` of `"points"` is allowed only on points cards.
9. Every `sources[].url` uses `https://`.
10. `last_verified` is not in the future, and is on or after every `sources[].retrieved` date.
11. Card fee: `period` is `"annual"` or `"monthly"`; waiver ids are unique; each `waived_amount` is at most the fee `amount`.
12. Sign-up bonuses: each part has `amount` > 0, `window_months` > 0 and a `frequency` of `"once"` or `"each_month"`.
13. Intro rates: `rate_unit` matches `reward_type`; `stacking` is `"replaces"` or `"adds"`; `categories` is `"all"` or a non-empty list with no repeats; `duration.value` > 0.
14. Shared caps: at least 2 categories, no repeats; each has an earn rule with no cap of its own; a category is in at most one shared cap.
15. Chosen categories: `1 ≤ choose ≤` the number of `options`; options have no repeats, exclude `everything_else` and have no fixed earn rule; `rate_unit` matches `reward_type`.

## Last-verified policy

Card terms change, so data ages. The app checks how old each record is on the day a result is produced:

| Age of `last_verified` | Status | What the app does |
|---|---|---|
| 0–90 days | **current** | Normal result; shows the date |
| 91–180 days | **aging** | Result is shown with a visible warning: "Terms last checked on DATE; they may have changed" |
| More than 180 days | **stale** | No verdict. The app explains that the data is too old and links to the sources |

To re-verify a card, a person opens every source URL, checks every field, updates the record and sets `last_verified` to that day. Each update is one commit, with a message naming the card.

## Sample card (fictional)

This card **does not exist**. It shows the format and is used in tests only. It never appears in the app's card list.

```json
{
  "id": "example_maple_rewards_visa",
  "name": "Example Maple Rewards Visa (FICTIONAL)",
  "issuer": "Example Bank of Canada (fictional)",
  "network": "visa",
  "reward_type": "points",
  "last_verified": "2026-12-01",
  "sources": [
    { "url": "https://example.com/maple-rewards-terms", "retrieved": "2026-12-01" }
  ],
  "card_fee": { "amount": 120, "period": "annual", "additional_card": 30,
                "first_year_waived": false, "waivers": [] },
  "earn_rules": [
    { "category": "grocery", "rate": 4, "rate_unit": "points_per_dollar",
      "cap": { "amount": 1000, "period": "monthly" }, "rate_after_cap": 1 },
    { "category": "dining", "rate": 3, "rate_unit": "points_per_dollar",
      "cap": null, "rate_after_cap": null },
    { "category": "everything_else", "rate": 1, "rate_unit": "points_per_dollar",
      "cap": null, "rate_after_cap": null }
  ],
  "shared_caps": [],
  "chosen_categories": [],
  "intro_rates": [],
  "points_program": {
    "name": "Maple Points (fictional)",
    "cents_per_point": { "low": 0.5, "mid": 1.0, "high": 1.5 },
    "valuation_basis": "low = statement credit; mid = travel booked through the issuer; high = best partner transfers"
  },
  "signup_bonuses": [
    { "amount": 20000, "unit": "points", "min_spend": 3000, "window_months": 3,
      "frequency": "once", "offer_ends": null }
  ],
  "perks": [
    { "id": "lounge_passes", "name": "Two airport lounge passes per year",
      "description": "Two single-use lounge visits each card year.",
      "value_if_used": { "low": 0, "high": 80 },
      "requires_user_confirmation": true }
  ],
  "fees": { "fx_fee_percent": 2.5, "purchase_apr": 20.99, "cash_advance_apr": 22.99 },
  "notes": "Fictional card for documentation and tests."
}
```

### Hand check for the sample card

These numbers become the first calculator test. They assume this spending: groceries $600 a month, dining $200 a month, everything else $1,000 a month, no foreign-currency spending, no balance carried, perk not used, points valued at the **mid** rate (1.0 cent).

| Line | Calculation | Year 1 | Year 2+ |
|---|---|---|---|
| Grocery (under the $1,000/month cap) | 600 × 12 × 4 = 28,800 points | $288.00 | $288.00 |
| Dining | 200 × 12 × 3 = 7,200 points | $72.00 | $72.00 |
| Everything else | 1,000 × 12 × 1 = 12,000 points | $120.00 | $120.00 |
| Sign-up bonus (spend $5,400 in 3 months ≥ $3,000) | 20,000 points | $200.00 | — |
| Annual fee | | −$120.00 | −$120.00 |
| **Net annual value** | | **$560.00** | **$360.00** |

At the **low** point value (0.5 cents) the same spending gives year 1 = $220.00 and year 2+ = $120.00. At the **high** value (1.5 cents) it gives year 1 = $900.00 and year 2+ = $600.00. So the range shown to the user is year 1: $220 to $900, year 2+: $120 to $600.

**Break-even for year 2+** (spending held in the same proportions): the yearly rewards must equal the $120 fee. At the mid value this spending earns $480 a year on $21,600 of spending, so break-even is $120 ÷ ($480 ÷ $21,600) = **$5,400 a year**, or $450 a month.
