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
| `annual_fee` | object | yes | See below |
| `earn_rules` | list of objects | yes, at least 1 | See below; must include exactly one `"everything_else"` rule |
| `points_program` | object | only if `reward_type` is `"points"` | See below |
| `signup_bonus` | object or `null` | yes | See below |
| `perks` | list of objects | yes (may be empty) | See below |
| `fees` | object | yes | Foreign transaction fee and interest rates |
| `notes` | string | no | Plain-language caveats copied or summarized from the terms |

### `annual_fee`

| Field | Type | Meaning |
|---|---|---|
| `primary` | number ≥ 0 | Yearly fee for the main cardholder |
| `additional_card` | number ≥ 0 | Yearly fee per extra cardholder |
| `first_year_waived` | boolean | `true` if the fee is waived in year 1 |

### `earn_rules[]`

| Field | Type | Meaning |
|---|---|---|
| `category` | one of the categories below | Spending category this rule covers |
| `rate` | number | Points per dollar, or percent cash back |
| `rate_unit` | `"points_per_dollar"` or `"percent"` | Unit of `rate`; must match `reward_type` |
| `cap` | object or `null` | `{ "amount": number, "period": "monthly" \| "annual" }`: spending limit at this rate |
| `rate_after_cap` | number or `null` | Rate once the cap is reached; required when `cap` is set |

**Allowed categories:** `grocery`, `dining`, `gas`, `transit`, `travel`, `recurring_bills`, `drugstore`, `entertainment`, `streaming`, `foreign_currency`, `everything_else`.

### `points_program` (points cards only)

| Field | Type | Meaning |
|---|---|---|
| `name` | string | Program name |
| `cents_per_point` | `{low, mid, high}` | Our assumed value of one point, in cents. This is an **assumption**, not a card term |
| `valuation_basis` | string | How the three values were chosen (for example, "low = statement credit; high = transfer to airline partners") |

### `signup_bonus`

| Field | Type | Meaning |
|---|---|---|
| `amount` | number > 0 | Bonus size, in points or dollars |
| `unit` | `"points"` or `"dollars"` | Unit of `amount` |
| `min_spend` | number ≥ 0 | Spending needed to earn the bonus |
| `window_months` | integer > 0 | Months allowed to reach `min_spend` |
| `offer_ends` | date or `null` | End date of the offer, if published |

The bonus counts only in **year 1**.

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
5. Range checks: points rates 0–20 per dollar; cash-back rates 0–10 %; `fx_fee_percent` 0–5; APRs 0–40; fees 0–2,000.
6. `cap.amount` > 0 and `rate_after_cap` is set when there is a cap.
7. `low ≤ mid ≤ high` for `cents_per_point`; `low ≤ high` for every perk value; all values ≥ 0.
8. `points_program` is present only for points cards; `signup_bonus.unit` is `"points"` only for points cards.
9. Every `sources[].url` uses `https://`.
10. `last_verified` is not in the future, and is on or after every `sources[].retrieved` date.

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
  "annual_fee": { "primary": 120, "additional_card": 30, "first_year_waived": false },
  "earn_rules": [
    { "category": "grocery", "rate": 4, "rate_unit": "points_per_dollar",
      "cap": { "amount": 1000, "period": "monthly" }, "rate_after_cap": 1 },
    { "category": "dining", "rate": 3, "rate_unit": "points_per_dollar",
      "cap": null, "rate_after_cap": null },
    { "category": "everything_else", "rate": 1, "rate_unit": "points_per_dollar",
      "cap": null, "rate_after_cap": null }
  ],
  "points_program": {
    "name": "Maple Points (fictional)",
    "cents_per_point": { "low": 0.5, "mid": 1.0, "high": 1.5 },
    "valuation_basis": "low = statement credit; mid = travel booked through the issuer; high = best partner transfers"
  },
  "signup_bonus": {
    "amount": 20000, "unit": "points",
    "min_spend": 3000, "window_months": 3, "offer_ends": null
  },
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
