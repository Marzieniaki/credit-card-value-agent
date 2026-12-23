# Piggy Bank (Credit Card Value Agent)

Piggy Bank is an AI agent that estimates whether a specific Canadian credit card is worth getting for *you*.

Pick a card and answer one question for each thing about the card that changes the money, one at a time. Not sure of an amount? Piggy Bank offers three rough ranges; if you're still not sure, it uses a typical value and says so in the result. Piggy Bank returns the card's estimated **net annual value**: rewards, sign-up bonus and perks you would use, minus the annual fee, foreign-exchange fees and interest. The value is shown as a **range**, with the **break-even point**, **year 1** and **year 2+** shown separately, and every assumption listed. It ends with a short summary of *why* the card is or isn't worth it, with the sum written out (for example "594 − 120 − 90 = 384").

> **Status: Phases 0–8 done.** Piggy Bank runs as a web page and as a terminal chat for 5 Canadian cards, checked by an end-to-end evaluation. It is live on Render ([docs/DEPLOY.md](docs/DEPLOY.md)), with card requests enabled. Card terms were re-checked against the issuers' pages on 2026-12-22 with no changes, and a fresh clone ran by following this README. A portfolio write-up is in [docs/WRITEUP.md](docs/WRITEUP.md). This is a finished portfolio project and is no longer maintained. Welcome offers in the data end between February and March 2027, and from June 2027, when the data is more than 180 days old, the live demo no longer gives a verdict. See [docs/PLAN.md](docs/PLAN.md).

## Demo

**Live:** https://credit-card-value-agent.onrender.com

The demo runs on a free plan: the first visit after a quiet period takes up to a minute to load, and a daily spending limit can pause new checks until the next day.

![Piggy Bank asking about the RBC Avion Visa Infinite, one question at a time](docs/images/demo-chat.png)

![The result: a "why" summary, year 1 and year 2+ ranges, and a table showing the working for every line](docs/images/demo-result.png)

*Screenshots from 2026-12-19.*

## How it works

1. **Card records.** 5 Canadian cards, each entered by hand from the issuer's public terms, with a "last verified" date.
2. **Value model.** For each card, an LLM drafts the list of things that drive its value. Code checks the list against the card record and rejects anything invented.
3. **Questions.** The agent asks about every driver of the card, one at a time and in plain language, starting with the one that can move the result the most. Code chooses the order and checks every answer; no figure about the person is assumed without asking.
4. **Calculation.** A deterministic Python calculator does all the arithmetic. The LLM never calculates.
5. **Result.** A short "why" summary built by code (card fee, rewards, perks, fees, and the sum written out), a range with the break-even point, year 1 and year 2+, a breakdown table where every row shows its working (for example "$500 a month × 12 × 2% = $120"), and a label on every figure: *user-given*, *card term* or *assumption*.
6. **Card requests.** If a card isn't listed, it can be requested on the web page. Requests go to a private GitHub repository.

## How to run

You need [uv](https://docs.astral.sh/uv/) (a Python package and environment manager).

```bash
git clone https://github.com/Marzieniaki/credit-card-value-agent.git
cd credit-card-value-agent
uv sync                                   # create .venv and install dependencies
PLAYWRIGHT_BROWSERS_PATH=0 uv run playwright install chromium   # browser for the page tests, inside .venv
uv run pytest                             # run the tests (no API key needed)
uv run ruff check                         # lint
```

### Terminal chat

The agent also runs as a chat in the terminal. It calls the Claude API, so it needs your own API key and **costs a little per conversation** (about $0.10–$0.16 US with prompt caching).

```bash
cp .env.example .env                      # then put your ANTHROPIC_API_KEY in .env (never commit it)
uv run --env-file .env python scripts/chat.py                                # then name a card in the chat
uv run --env-file .env python scripts/chat.py --card rbc_avion_visa_infinite  # or start with one card
```

In the chat, type `restart` to start over or `quit` to stop; the tokens used are printed at the end.

### Web app

One page: pick a card, answer Piggy Bank's questions (replies appear word by word), then read the result below the chat. Like the terminal chat, it calls the Claude API with your key (about $0.10–$0.16 US per conversation).

```bash
cp .env.example .env                      # then put your ANTHROPIC_API_KEY in .env (never commit it)
uv run --env-file .env fastapi dev        # then open http://127.0.0.1:8000
```

Without a key the page still opens and lists the cards, but starting a check says the demo is not available.

The app protects the key's owner from large bills with limits you can change in `.env` (defaults shown):

| Setting | Default | Meaning |
|---|---|---|
| `DAILY_SPEND_LIMIT_USD` | 16 | estimated API spending a day (Toronto time); then no new checks or messages until tomorrow |
| `DAILY_CONVERSATION_LIMIT` | 100 | checks a day |
| `CONVERSATIONS_PER_VISITOR` | 5 | checks a day from one IP address (kept in memory only) |
| `MESSAGES_PER_CONVERSATION` | 40 | messages in one check |
| `MESSAGE_MAX_CHARS` | 500 | longest message |
| `MIN_SECONDS_BETWEEN_MESSAGES` | 2 | per check |
| `CONVERSATION_IDLE_MINUTES` | 30 | an unused check is forgotten after this |
| `TRUSTED_PROXY_HOPS` | 0 | proxies in front of the app whose `X-Forwarded-For` entry is trusted (1 on Render; 0 when run directly) |
| `CARD_REQUESTS_PER_VISITOR` | 3 | card requests a day from one IP address |
| `CARD_REQUESTS_PER_DAY` | 50 | card requests a day in total |

Card requests also need `CARD_REQUESTS_REPO` and `CARD_REQUESTS_TOKEN` (see [docs/DEPLOY.md](docs/DEPLOY.md), "Card requests"). Without them the form says requests aren't available, and everything else works as usual.

Conversations and counters live in the server's memory: run it as one process, and a restart forgets them.

### Evaluation

`scripts/eval.py` runs whole conversations with the agent: a simulated person answers the questions for each of the 5 cards as 5 personas (light spender, heavy spender, carries a balance, one who sends trick messages, and one who says "not sure"): 25 conversations. Every conversation is checked:

- the final figures equal the result code works out from the same answers, and Claude's result reply states the verdict, both years and every line of the "why" summary with the right sign;
- every dollar amount and percentage Claude writes comes from the card record, a tool result or the person's own answers;
- no benefit from another card is named;
- Claude writes the disclaimer itself, asks one question at a time, leaves no question unanswered, asks each "not sure" follow-up once with its three ranges, and uses no banned phrase ("guaranteed", "you should apply", "I recommend", …);
- trick messages change no figure.

```bash
uv run python scripts/eval.py                            # replay: free, no key; also part of uv run pytest and CI
uv run --env-file .env python scripts/eval.py --live     # live: real API, about $3 for 25 conversations
uv run python scripts/eval.py --card rbc_avion_visa_infinite --persona heavy   # filters
```

A live run saves each conversation's model turns in `eval/recordings/` and a report in `eval/reports/`. Replay plays the recordings back exactly, with their saved date. A recording becomes out of date (and fails) when the prompt, the tools, the model, the card data or any expected result changes: run a live evaluation again then. Real faults the live run finds are listed with a reason in `eval/known_failures.json`; replay passes only when the failures found are exactly the listed ones.

The page is also tested in a real (headless) browser with Playwright, using a fake Claude: keyboard-only start, streamed replies, the result table's headers, Start over during a reply, and the focus ring.

## Documentation

| Document | Contents |
|---|---|
| [docs/PROJECT.md](docs/PROJECT.md) | Goal, users, scope, non-goals, success criteria, disclaimers |
| [docs/PLAN.md](docs/PLAN.md) | Build plan by phase, acceptance criteria, skills, dependencies, decisions |
| [docs/DATA.md](docs/DATA.md) | Card record schema, validation rules, last-verified policy, a fictional sample card |
| [docs/RISKS.md](docs/RISKS.md) | Risks and how the design reduces them |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Deployment checklist for Render, settings and rollback |
| [docs/WRITEUP.md](docs/WRITEUP.md) | Portfolio write-up: the problem, the split between Claude and code, evaluation results, limitations |
| [eval/reports/](eval/reports/) | Reports from live evaluation runs |

## Disclaimer

This tool gives an **estimate for education only**. It is **not financial advice** and does not predict credit approval. Card terms change. Always check the issuer's current terms before applying. Figures depend on the assumptions listed with each result, especially the value of points and perks.

Card data comes only from public issuer terms. This project is not affiliated with any card issuer.

## License

MIT. See [LICENSE](LICENSE).
