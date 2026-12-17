# Credit Card Value Agent

An AI agent that estimates whether a specific Canadian credit card is worth getting for *you*.

Pick a card and answer a few questions about how you spend. The agent returns the card's estimated **net annual value**: rewards, sign-up bonus and perks you would use, minus the annual fee, foreign-exchange fees and interest. The value is shown as a **range**, with the **break-even point**, **year 1** and **year 2+** shown separately, and every assumption listed.

> **Status: Phases 0–5 done.** The agent works today as a terminal chat for 5 Canadian cards. Next: Phase 6, the web app. See [docs/PLAN.md](docs/PLAN.md).

## How it works

1. **Card records.** 5 to 10 Canadian cards, each entered by hand from the issuer's public terms, with a "last verified" date.
2. **Value model.** For each card, an LLM drafts the list of things that drive its value. Code checks the list against the card record and rejects anything invented.
3. **Questions.** Code works out which unknown could change the verdict the most. The agent asks about it in plain language, one question at a time, up to 8 questions.
4. **Calculation.** A deterministic Python calculator does all the arithmetic. The LLM never calculates.
5. **Result.** A range with the break-even point, year 1 and year 2+, a breakdown table, and a label on every figure: *user-given*, *card term* or *assumption*.

## How to run

You need [uv](https://docs.astral.sh/uv/) (a Python package and environment manager).

```bash
git clone https://github.com/Marzieniaki/credit-card-value-agent.git
cd credit-card-value-agent
uv sync                                   # create .venv and install dependencies
uv run pytest                             # run the tests (no API key needed)
uv run ruff check                         # lint
```

### Terminal chat

The agent runs today as a chat in the terminal. It calls the Claude API, so it needs your own API key and **costs a little per conversation** (about $0.10 US with prompt caching).

```bash
cp .env.example .env                      # then put your ANTHROPIC_API_KEY in .env (never commit it)
uv run --env-file .env python scripts/chat.py                                # then name a card in the chat
uv run --env-file .env python scripts/chat.py --card rbc_avion_visa_infinite  # or start with one card
```

In the chat, type `restart` to start over or `quit` to stop; the tokens used are printed at the end.

### Web app

Not built yet (Phase 6). It will start with `uv run fastapi dev`.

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
