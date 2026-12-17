"""Evaluate the agent end to end (Phase 7).

Replay (default, free, no key): plays back eval/recordings and checks every conversation.
    uv run python scripts/eval.py
Live (paid, about $0.10 a conversation; needs approval): records new conversations.
    uv run --env-file .env python scripts/eval.py --live
Filters: --card ID, --persona NAME. Exit status 1 if any failure is not a listed known failure.
"""

import argparse
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from ccva.eval.checks import run_checks
from ccva.eval.expected import ROOT
from ccva.eval.personas import PERSONAS, RUNS
from ccva.eval.record import live_one, recording_path, replay
from ccva.eval.report import Row, compare, load_known, render

EVAL = ROOT / "eval"
COST_PER_CONVERSATION = "0.10"


def _default_client():
    import anthropic

    return anthropic.Anthropic()


def main(
    argv: list[str] | None = None,
    eval_dir: Path = EVAL,
    client_factory: Callable = _default_client,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="call the real API (paid)")
    parser.add_argument("--card", help="only this card id")
    parser.add_argument("--persona", choices=PERSONAS, help="only this persona")
    args = parser.parse_args(argv)
    runs = [
        (c, p)
        for c, p in RUNS
        if (args.card is None or c == args.card) and (args.persona is None or p == args.persona)
    ]
    if not runs:
        print("No conversation matches those filters.")
        return 1
    known = load_known(eval_dir / "known_failures.json")
    folder = eval_dir / "recordings"
    rows: list[Row] = []

    if args.live:
        print(f"Live run: {len(runs)} conversations, about ${COST_PER_CONVERSATION} each.")
        client = client_factory()
        today = today or date.today()
        for card_id, persona in runs:
            print(f"  {card_id} / {persona} ...", flush=True)
            rows.append(live_one(card_id, persona, client, today, folder))
        mode, day = "live", today
    else:
        paths = [recording_path(folder, c, p) for c, p in runs]
        paths = [p for p in paths if p.exists()]
        if not paths:
            print("No recordings yet. Run a live evaluation first (paid, needs approval).")
            return 0
        for path in paths:
            conv = replay(path)
            rows.append(
                Row(
                    conv.card_id,
                    conv.persona,
                    run_checks(conv),
                    conv.session.asked,
                    dict(conv.session.tokens),
                )
            )
        mode, day = "replay", today or date.today()

    text = render(rows, mode, day, known)
    print(text)
    if args.live:
        report = eval_dir / "reports" / f"{day.isoformat()}-live.md"
        report.write_text(text)
        print(f"Report saved to {report}")
    problems = compare({(r.card_id, r.persona): r.failures for r in rows}, known)
    for problem in problems:
        print("PROBLEM:", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
