"""The honest result (spec: "The result"): verdict, a range for each year, the breakdown,
every assumption, the last-verified date and warnings. Every figure comes from code."""

from decimal import Decimal

from ccva.agent.session import BALANCE, AgentError, Session, money
from ccva.calculator import MoneyRange, calculate
from ccva.cards import freshness
from ccva.questions import Answers, net_value_range, result_range
from ccva.questions.evaluate import YES_NO_KINDS, profile_for
from ccva.value_model import Driver

CONDITIONAL_WARNING = (
    "Worth it if you pay your balance in full each month. If you carry a balance, interest "
    "will likely outweigh the rewards."
)
BALANCE_WARNING = "Interest usually outweighs any rewards."


def _range(r: MoneyRange) -> dict:
    return {"low": money(r.low), "mid": money(r.mid), "high": money(r.high)}


def _label(session: Session, d: Driver) -> str:
    card = session.card
    if d.kind == "spend_category":
        return f"Monthly spend on {(d.ref or d.id).replace('_', ' ')}"
    if d.kind == "foreign_spend":
        return "Monthly spend in foreign currencies"
    if d.kind == "carried_balance":
        return "Balance carried after the due date"
    if d.kind == "perk_use":
        names = {p.id: p.name for p in card.perks}
        return f"Uses {names.get(d.ref or '', d.ref)}"
    if d.kind == "fee_waiver":
        conditions = {w.id: w.condition for w in card.card_fee.waivers}
        return f"Fee waiver ({conditions.get(d.ref or '', d.ref)})"
    if d.kind == "redemption_style":
        return "How points are redeemed"
    return "Extra cards"


def _shown(d: Driver, value: Decimal) -> str:
    unit = d.plausible_range.unit
    if unit == "dollars_per_month":
        return f"${money(value)} a month"
    if unit == "dollars":
        return f"${money(value)}"
    if unit == "chance":
        return "yes" if value else "no"
    if unit == "cents_per_point":
        return f"{value} cents a point"
    return str(int(value))


def fill_ins(session: Session) -> tuple[dict[str, Decimal], list[str]]:
    """A value for every driver: known answers as given, the rest typical (yes/no as no),
    each fill-in listed as an assumption."""
    values: dict[str, Decimal] = {}
    notes: list[str] = []
    for d in session.model.drivers:
        if d.id in session.answers.known:
            values[d.id] = session.answers.known[d.id]
            continue
        yes_no = d.kind in YES_NO_KINDS
        value = Decimal(0) if yes_no else d.plausible_range.typical
        values[d.id] = value
        why = "you did not know" if d.id in session.answers.dont_know else "it was not asked"
        kind = "the cautious choice" if yes_no else "typical"
        notes.append(f"{_label(session, d)}: assumed {_shown(d, value)} ({kind}), because {why}.")
    return values, notes


def build_result(session: Session) -> dict:
    if not session.finished or session.decision is None:
        raise AgentError("The interview is not finished; keep asking the current question.")
    card, model, today = session.card, session.model, session.today
    answers = session.answers
    if session.conditional:
        answers = Answers(
            known=dict(answers.known) | {BALANCE: Decimal(0)},
            dont_know=answers.dont_know - {BALANCE},
        )
    values, notes = fill_ins(session)
    breakdown = calculate(card, profile_for(model, values), today)

    warnings = []
    if session.conditional:
        warnings.append(CONDITIONAL_WARNING)
    if session.answers.known.get(BALANCE, Decimal(0)) > 0:
        warnings.append(BALANCE_WARNING)
    if freshness(card, today) == "aging":
        warnings.append(
            f"Terms last checked on {card.last_verified.isoformat()}; they may have changed."
        )

    result = {
        "verdict": "worth_it_if_paid_in_full" if session.conditional else session.decision.status,
        "ranges": {
            year: _range(result_range(card, model, answers, today, year))
            for year in ("year1", "year2_plus")
        },
        "if_paid_in_full": session.conditional,
        "warnings": warnings,
        "breakdown": breakdown.model_dump(mode="json"),
        "assumptions": list(breakdown.assumptions) + notes,
        "last_verified": card.last_verified.isoformat(),
        "sources": [s.url for s in card.sources],
    }
    if session.conditional:
        worst = net_value_range(card, model, session.answers, today).low
        result["worst_case_with_balance"] = money(worst)
    return result
