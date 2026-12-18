"""Chat with the agent in the terminal.

Run:  uv run --env-file .env python scripts/chat.py [--card ID]

Every message calls the Claude API and costs money. Type quit to stop, restart to start over.
"""

import argparse
import os
from datetime import date
from pathlib import Path

from ccva.agent import AGENT_NAME, INTRO, AgentError, Session, run_turn
from ccva.cards import load_all_cards
from ccva.value_model import load_all_value_models

ROOT = Path(__file__).resolve().parent.parent
NOTICE = (
    "This chat calls the Claude API, which costs a little per message. "
    "Type quit to stop, restart to start over."
)


def _default_client():
    import anthropic

    return anthropic.Anthropic()


def main(
    argv: list[str] | None = None,
    client_factory=None,
    input_fn=input,
    print_fn=print,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--card", help="start with this card id")
    args = parser.parse_args(argv)

    today = today or date.today()
    cards = load_all_cards(ROOT / "data" / "cards", today=today)
    models = load_all_value_models(ROOT / "data" / "value_models", cards)
    if args.card and args.card not in cards:
        print_fn(f"Unknown card id: {args.card}. Known ids: {', '.join(cards)}")
        return 1
    if client_factory is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print_fn(
                "ANTHROPIC_API_KEY is not set. Run: uv run --env-file .env python scripts/chat.py"
            )
            return 1
        client_factory = _default_client
    if args.card:
        try:
            Session(today=today, cards=cards, models=models, card_id=args.card)
        except AgentError as exc:
            print_fn(str(exc))
            return 1
    client = client_factory()
    print_fn(NOTICE)
    print_fn(f"\n{AGENT_NAME}: {INTRO}\n")

    totals = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }
    session = None

    def say(user_text: str) -> None:
        print_fn(f"{AGENT_NAME}: ", end="", flush=True)
        try:
            run_turn(session, user_text, client, on_text=lambda t: print_fn(t, end="", flush=True))
        except KeyboardInterrupt:  # Ctrl-C stops this reply, not the chat
            print_fn("\nStopped.")
        except Exception as exc:  # the API failed; keep the chat alive
            print_fn(f"\nThe API call failed ({type(exc).__name__}). Try again, or type restart.")
        print_fn("")

    def start() -> Session:
        nonlocal session
        if session is not None:
            for key in totals:
                totals[key] += session.tokens[key]
        session = Session(today=today, cards=cards, models=models, card_id=args.card)
        if args.card:
            opening = f"I'd like to check whether the {cards[args.card].name} is worth it for me."
            print_fn(f"> {opening}")
            say(opening)
        return session

    start()
    while True:
        try:
            line = input_fn("> ").strip()
        except (EOFError, KeyboardInterrupt):
            line = "quit"
        if not line:
            continue
        if line.lower() == "quit":
            for key in totals:
                totals[key] += session.tokens[key]
            print_fn(
                f"Tokens used: {totals['input_tokens']} input, {totals['output_tokens']} output "
                f"(input: {totals['cache_read_input_tokens']} read from cache, "
                f"{totals['cache_creation_input_tokens']} written to cache)."
            )
            return 0
        if line.lower() == "restart":
            print_fn("Starting over.")
            start()
            continue
        say(line)


if __name__ == "__main__":
    raise SystemExit(main())
