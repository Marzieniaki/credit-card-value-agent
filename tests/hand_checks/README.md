# Hand-checked cases for the real cards

Each file works one real card for the two personas in the calculator design, by hand, from the
card file and the design rules only. `tests/calculator/test_calc_real_cards.py` checks that
`calculate()` gives the same totals and break-even.

- **Date:** today = 2026-12-11, so every offer in the data is still open.
- **Light** = $1,000 a month: grocery 300, dining 100, gas 100, recurring_bills 100, streaming 20, everything_else 380.
- **Heavy** = $4,850 a month: grocery 1,200, dining 500, gas 300, transit 100, travel 400, recurring_bills 300, drugstore 100, entertainment 100, streaming 50, foreign_currency 300, everything_else 1,500.
- Neither persona uses a perk that needs confirming, meets a fee waiver, has extra cards or carries a balance. Automatic perks are worth $0 – $0, so they add nothing.
- Points cards show low / mid / high at the card's point values. Cash-back cards have one value, so the three are equal.
- Each line is rounded to cents first; totals are sums of rounded lines. Costs are negative.
- Break-even is the monthly spend at which year 2+ value is $0, keeping the persona's mix. No cap binds for these personas, so year 2+ value is a straight line: break-even = yearly fixed cost ÷ (year 2+ value per $1 of monthly spend).
