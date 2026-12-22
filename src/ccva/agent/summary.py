"""The short "why" summary at the end (Piggy Bank design, Goal 4).

Built only from the result table's year 2+ lines, so its sum always matches the table.
Claude repeats it; it never computes it.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from ccva.calculator.money_text import MINUS, money_text, number_text

# (label, the breakdown line kinds or keys it gathers), in the order they are shown
GROUPS = [
    ("Card fee", lambda line: line["key"] == "card_fee"),
    ("Extra cards", lambda line: line["key"] == "additional_cards"),
    ("Interest on your balance", lambda line: line["kind"] == "interest"),
    ("Rewards on your spending", lambda line: line["kind"] == "earn"),
    ("Perks you said you'd use", lambda line: line["kind"] == "perk"),
    ("Foreign transaction fees", lambda line: line["kind"] == "fx_fee"),
]

ESTIMATE_NOTES = {
    "rough": " (includes a rough answer)",
    "typical": " (includes a typical value you weren't sure about)",
}

TITLES = {
    "worth_it": "Why it's worth it for you",
    "not_worth_it": "Why it isn't worth it for you",
    "worth_it_if_paid_in_full": "Worth it only if you pay in full each month",
}


@dataclass(frozen=True)
class SummaryFacts:
    """What the summary needs beyond the result table."""

    monthly_spend: Decimal  # total monthly spending used in the table
    cents_per_point: Decimal | None  # the point value the table uses (mid); None for cash back
    depends_on: str | None = None  # for "depends": the unknown with the biggest effect
    # breakdown line key -> "rough" (uses a bracket answer) or "typical" (uses a "not sure")
    estimates: dict[str, str] = field(default_factory=dict)


def _year2(line: dict) -> Decimal:
    return Decimal(line["year2_plus"]["mid"])


def _signed(amount: Decimal) -> str:
    return money_text(amount) if amount < 0 else "+" + money_text(amount)


def _plain(amount: Decimal) -> str:
    return money_text(amount).replace("$", "")


def _rewards_working(lines: list[dict], facts: SummaryFacts) -> str:
    n = len(lines)
    where = "in 1 category" if n == 1 else f"across {n} categories"
    text = f"on {money_text(facts.monthly_spend)} a month {where}"
    if facts.cents_per_point is not None:
        text += f", with points valued at about {number_text(facts.cents_per_point)}¢ each"
    return text + (
        " (worked out in the table below)" if n == 1 else " (each one in the table below)"
    )


def _working(label: str, lines: list[dict], facts: SummaryFacts) -> str:
    if label == "Rewards on your spending":
        return _rewards_working(lines, facts)
    if len(lines) == 1:
        line = lines[0]
        return (
            f"{line['label']}: {line['working']}" if label.startswith("Perks") else line["working"]
        )
    return " and ".join(line["label"] for line in lines) + " (each one in the table below)"


def _title(verdict: str, facts: SummaryFacts) -> str:
    if verdict in TITLES:
        return TITLES[verdict]
    return f"It's close: it depends on {facts.depends_on or 'your answers'}"


def _total_label(total: Decimal) -> str:
    if total > 0:
        return "You come out ahead"
    return "You'd lose" if total < 0 else "You break even"


def _sum_text(amounts: list[Decimal], total: Decimal) -> str:
    """ "263.47 + 50 − 120 = 193.47": gains first, then costs. Empty for a single line."""
    if len(amounts) < 2:
        return ""
    gains = [a for a in amounts if a > 0]
    costs = [a for a in amounts if a < 0]
    text = " + ".join(_plain(a) for a in gains)
    for i, cost in enumerate(costs):
        text += f" {MINUS} {_plain(-cost)}" if text or i else f"{MINUS}{_plain(-cost)}"
    return f"{text} = {_plain(total)}"


def _year1_note(lines: list[dict], total: Decimal) -> str:
    def extra(kind: str) -> Decimal:
        return sum(
            (Decimal(line["year1"]["mid"]) for line in lines if line["kind"] == kind), Decimal(0)
        )

    bonus, intro = extra("bonus"), extra("intro")
    if bonus + intro <= 0:
        return ""
    what = {
        (True, False): "welcome bonus",
        (False, True): "intro offer",
        (True, True): "welcome bonus and intro offer",
    }[(bonus > 0, intro > 0)]
    amount = money_text(bonus + intro)
    if total == 0:
        return f"Worth it in year 1 for the {amount} {what}, then it breaks even."
    return f"In year 1 you also get the {amount} {what}."


def build_summary(result: dict, facts: SummaryFacts) -> dict:
    table = result["breakdown"]["lines"]
    lines = []
    for label, belongs in GROUPS:
        members = [line for line in table if belongs(line) and _year2(line) != 0]
        amount = sum((_year2(line) for line in members), Decimal(0))
        if amount == 0:
            continue
        marks = {facts.estimates.get(line["key"], "") for line in members}
        estimate = "typical" if "typical" in marks else "rough" if "rough" in marks else ""
        lines.append(
            {
                "label": label,
                "amount": f"{amount:.2f}",
                "amount_text": _signed(amount),
                "working": _working(label, members, facts) + ESTIMATE_NOTES.get(estimate, ""),
                "estimate": estimate,
            }
        )
    total = Decimal(result["breakdown"]["year2_plus"]["mid"])
    return {
        "title": _title(result["verdict"], facts),
        "lines": lines,
        "total": f"{total:.2f}",
        # the label carries the sign: "You'd lose $35.80", not "You'd lose −$35.80"
        "total_text": money_text(abs(total)),
        "total_label": _total_label(total),
        "sum_text": _sum_text([Decimal(line["amount"]) for line in lines], total),
        "year1_note": _year1_note(table, total),
    }
