"""Draft value models with Claude and write them to data/value_models/.

Run:  uv run --env-file .env python scripts/draft_value_models.py [--card ID] [--force]

This calls the Claude API and costs money. Read every file it writes before committing it.
By default it drafts only cards whose model is missing or stale.
"""

import argparse
import os
import sys
from pathlib import Path

from ccva.cards import load_all_cards
from ccva.value_model import ValueModelError, draft_value_model
from ccva.value_model.store import dump_value_model, needs_draft

ROOT = Path(__file__).resolve().parent.parent
CARDS_DIR = ROOT / "data" / "cards"
OUT_DIR = ROOT / "data" / "value_models"


class _Recorder:
    """Wraps a client so the script can print token use without changing draft_value_model."""

    def __init__(self, client):
        self._client = client
        self.last = None
        self.beta = self
        self.messages = self

    def parse(self, **kwargs):
        self.last = self._client.beta.messages.parse(**kwargs)
        return self.last


def _default_client():
    import anthropic

    return anthropic.Anthropic()


def main(argv: list[str] | None = None, client_factory=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--card", help="draft only this card id")
    parser.add_argument("--force", action="store_true", help="redraft even current models")
    args = parser.parse_args(argv)

    cards = load_all_cards(CARDS_DIR)
    if args.card:
        if args.card not in cards:
            print(f"Unknown card id: {args.card}")
            return 1
        todo = [cards[args.card]]
    else:
        todo = [c for c in cards.values() if args.force or needs_draft(c, OUT_DIR / f"{c.id}.json")]
    if not todo:
        print("All value models are current.")
        return 0

    if client_factory is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print(
                "ANTHROPIC_API_KEY is not set. Run: "
                "uv run --env-file .env python scripts/draft_value_models.py"
            )
            return 1
        client_factory = _default_client

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = _Recorder(client_factory())
    exit_code = 0
    for card in todo:
        try:
            model = draft_value_model(card, client)
        except ValueModelError as exc:
            print(f"{card.id}: not written. {exc}")
            exit_code = 1
            continue
        (OUT_DIR / f"{card.id}.json").write_text(dump_value_model(model), encoding="utf-8")
        usage = client.last.usage
        print(f"{card.id}: {usage.input_tokens} in / {usage.output_tokens} out tokens")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
