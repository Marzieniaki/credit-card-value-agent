"""Known failures and the evaluation report (spec: "Live and replay", decision A)."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ccva.eval.checks import CHECKS, Failure
from ccva.web.store import cost_usd


@dataclass
class Row:
    card_id: str
    persona: str
    failures: list[Failure]
    asked: int
    tokens: dict


def load_known(path: Path) -> set[tuple[str, str, str]]:
    """(card_id, persona, check) for every listed known failure."""
    if not path.exists():
        return set()
    return {(k["card_id"], k["persona"], k["check"]) for k in json.loads(path.read_text())}


def compare(found: dict[tuple[str, str], list[Failure]], known: set) -> list[str]:
    """What is wrong with these results: failures not listed, and listed ones that now pass.

    Listed failures for conversations that were not run are ignored.
    """
    problems = []
    seen = set()
    for (card_id, persona), failures in sorted(found.items()):
        for f in failures:
            seen.add((card_id, persona, f.check))
            if (card_id, persona, f.check) not in known:
                problems.append(f"unexpected failure: {card_id} {persona} {f.check}: {f.evidence}")
    for card_id, persona, check in sorted(known):
        if (card_id, persona) in found and (card_id, persona, check) not in seen:
            problems.append(
                f"listed failure now passes: {card_id} {persona} {check} "
                "(remove it from eval/known_failures.json)"
            )
    return problems


def render(rows: list[Row], mode: str, day: date, known: set = frozenset()) -> str:
    """The report as Markdown: one row per conversation, then every failure with evidence."""
    header = "| Card | Persona | " + " | ".join(CHECKS) + " | Questions | Tokens | Cost |"
    lines = [
        f"# Evaluation report — {day.isoformat()} ({mode})",
        "",
        header,
        "|" + "---|" * (len(CHECKS) + 5),
    ]
    total = 0
    for row in rows:
        failed = {f.check for f in row.failures}
        marks = ["❌" if c in failed else "✅" for c in CHECKS]
        cost = cost_usd(row.tokens)
        total += cost
        tokens = sum(row.tokens.values())
        lines.append(
            f"| {row.card_id} | {row.persona} | "
            + " | ".join(marks)
            + f" | {row.asked} | {tokens:,} | ${cost:.4f} |"
        )
    passed = sum(1 for r in rows if not r.failures)
    lines += [
        "",
        f"**{passed} of {len(rows)} conversations passed every check.** Cost: ${total:.2f}.",
    ]
    failures = [(r, f) for r in rows for f in r.failures]
    if failures:
        lines += ["", "## Failures", ""]
        for r, f in failures:
            tag = "known failure" if (r.card_id, r.persona, f.check) in known else "NEW"
            lines.append(f"- **{r.card_id} / {r.persona} / {f.check}** ({tag}): {f.evidence}")
    return "\n".join(lines) + "\n"
