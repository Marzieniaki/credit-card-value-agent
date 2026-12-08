# Credit Card Value Agent

An AI agent that estimates whether a specific Canadian credit card is worth getting for *you*.

Pick a card and answer a few questions about how you spend. The agent returns the card's estimated **net annual value**: rewards, sign-up bonus and perks you would use, minus the annual fee, foreign-exchange fees and interest. The value is shown as a **range**, with the **break-even point**, **year 1** and **year 2+** shown separately, and every assumption listed.

> **Status: Phase 0 done (project setup and CI).** Next: Phase 1, card data. See [docs/PLAN.md](docs/PLAN.md).

## How it works

1. **Card records.** 5 to 10 Canadian cards, each entered by hand from the issuer's public terms, with a "last verified" date.
2. **Value model.** For each card, an LLM drafts the list of things that drive its value. Code checks the list against the card record and rejects anything invented.
3. **Questions.** Code works out which unknown could change the verdict the most. The agent asks about it in plain language, one question at a time, up to 8 questions.
4. **Calculation.** A deterministic Python calculator does all the arithmetic. The LLM never calculates.
5. **Result.** A range with the break-even point, year 1 and year 2+, a breakdown table, and a label on every figure: *user-given*, *card term* or *assumption*.

## How to run

You need [uv](https://docs.astral.sh/uv/) (a Python package and environment manager). The web app is not built yet; the test commands work today.

```bash
git clone https://github.com/Marzieniaki/credit-card-value-agent.git
cd credit-card-value-agent
uv sync                                   # create .venv and install dependencies
cp .env.example .env                      # then add your ANTHROPIC_API_KEY
uv run pytest                             # run the tests (no API key needed)
uv run ruff check                         # lint
uv run fastapi dev                        # start the web app (from Phase 6)
```

## Documentation

| Document | Contents |
|---|---|
| [docs/PROJECT.md](docs/PROJECT.md) | Goal, users, scope, non-goals, success criteria, disclaimers |
| [docs/PLAN.md](docs/PLAN.md) | Build plan by phase, acceptance criteria, skills, dependencies, decisions |
| [docs/DATA.md](docs/DATA.md) | Card record schema, validation rules, last-verified policy, a fictional sample card |
| [docs/RISKS.md](docs/RISKS.md) | Risks and how the design reduces them |

## Disclaimer

This tool gives an **estimate for education only**. It is **not financial advice** and does not predict credit approval. Card terms change. Always check the issuer's current terms before applying. Figures depend on the assumptions listed with each result, especially the value of points and perks.

Card data comes only from public issuer terms. This project is not affiliated with any card issuer.

## License

MIT. See [LICENSE](LICENSE).
