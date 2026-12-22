# Project: Credit Card Value Agent

## Goal

Help a person decide whether one specific Canadian credit card is worth getting, based on how *they* spend. The answer is an estimate shown as a range, with the break-even point and every assumption visible.

The user names a card or picks it from a list. The agent then:

1. Reads that card's terms from a structured, human-verified record.
2. Builds a **value model** for the card: the list of things that drive its value (spending categories, sign-up bonus, perks, fees, interest).
3. Asks about each thing that drives the card's value, one at a time and phrased for that card, starting with the one that can move the result the most.
4. Calculates the estimated **net annual value**: rewards (points or cash back), perks and sign-up bonus, minus the annual fee and other costs.
5. Returns a verdict as a **range**, with the **break-even point**, **year 1** and **year 2+** values shown separately, and every assumption listed.

The interface is a simple website with a chat panel and a results page.

## Users

- **Primary:** a person in Canada comparing a credit card they are considering. They know roughly how they spend, but not how much each card's rules are worth to them.
- **Secondary:** people reviewing this project as a portfolio piece. They want to see a clear split between the parts an LLM does well (understanding terms, asking good questions) and the parts code must do (arithmetic, validation).

## Scope (MVP)

- 5 to 10 Canadian credit cards, entered by hand from public issuer terms. Each record has a "last verified" date.
- A deterministic Python calculator with unit tests. Deterministic means the same inputs always give the same output, with no randomness and no LLM involved.
- An agent that generates its questions from each card's value model.
- A web chat UI with a results page that shows the breakdown table.

## Non-goals

- **No live scraping** of issuer websites. Card data is entered and verified by hand.
- **No credit approval prediction.** The agent does not guess whether a user would be approved.
- **No personalized financial advice.** The output is an estimate with a disclaimer.
- **No internal or employer-confidential product information.** Only public terms are used.
- **No comparison across cards in the MVP.** The verdict compares one card against having no card. "Is card A better than card B?" is future work (see [RISKS.md](RISKS.md), R7).

## How the work is split between the LLM and the code

| Task | Done by | Why |
|---|---|---|
| Reading terms and drafting the value model | LLM, then checked by code | Language understanding; code rejects anything not in the card record |
| Choosing which question to ask next | Code | It is a calculation: which unknown can move the result across break-even |
| Phrasing the question for this card | LLM | Natural, card-specific wording |
| All arithmetic | Code only | LLMs make arithmetic mistakes; results must be testable |
| Explaining the result | LLM, citing only tool output | Every figure is labelled *user-given*, *card term* or *assumption* |

## Success criteria

The MVP is done when all of these are true:

1. **Correct numbers.** For every card in the dataset, the calculator matches hand-calculated test cases to the cent.
2. **No invented features.** In the scripted evaluation conversations, the agent never mentions a perk, rate or fee that is not in the card record (0 violations).
3. **Focused questions.** The agent asks only about things that change the money for that card, one at a time, and assumes nothing about the person without asking. (The original target of at most 8 questions was dropped on 2026-12-18; see "After Phase 7: ask everything" in [PLAN.md](PLAN.md).)
4. **Honest output.** Every result shows a range (never a single number), the break-even point, year 1 and year 2+ separately, the full assumption list, the card's last-verified date and the disclaimer.
5. **Runnable by others.** A new user can clone the repository, follow the README and run the app locally in under 10 minutes.
6. **Automated checks.** CI (continuous integration: tests that run automatically on GitHub for every push) passes on `main`.

## Disclaimers

This disclaimer appears on every result and in the README:

> This tool gives an **estimate for education only**. It is **not financial advice** and does not predict credit approval. Card terms change. Always check the issuer's current terms before applying. Figures depend on the assumptions listed with each result, especially the value of points and perks.

Additional rules:

- Each card shows its **last verified** date. Stale cards are flagged or blocked (see [DATA.md](DATA.md)).
- If the user carries a balance, the results say plainly that interest usually outweighs any rewards.
- The project is not affiliated with any card issuer.
