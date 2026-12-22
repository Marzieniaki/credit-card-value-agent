"""The honest result (spec: "The result"): verdict, a range for each year, the breakdown,
every assumption, the last-verified date and warnings. Every figure comes from code."""

from decimal import Decimal

from ccva.agent.lines import foreign_folded, line_drivers
from ccva.agent.session import BALANCE, AgentError, Session, money
from ccva.agent.summary import SummaryFacts, build_summary
from ccva.calculator import MoneyRange, calculate
from ccva.calculator.earn import point_values
from ccva.calculator.money_text import money_text, number_text
from ccva.cards import freshness
from ccva.questions import Answers, net_value_range, result_range
from ccva.questions.evaluate import YES_NO_KINDS, profile_for
from ccva.questions.value_range import driver_swings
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
    if d.kind == "welcome_offer":
        return "Can get the new-cardholder offer"
    if d.kind == "redemption_style":
        return "How points are redeemed"
    return "Extra cards"


def _unknown_phrase(session: Session, d: Driver) -> str:
    """What the verdict still depends on, as the end of "It's close: it depends on ..."."""
    if d.kind == "spend_category":
        return f"how much you spend on {(d.ref or d.id).replace('_', ' ')}"
    if d.kind == "foreign_spend":
        return "how much you spend in foreign currencies"
    if d.kind == "carried_balance":
        return "whether you carry a balance"
    if d.kind == "perk_use":
        names = {p.id: p.name for p in session.card.perks}
        return f"whether you use {names.get(d.ref or '', d.ref)}"
    if d.kind == "fee_waiver":
        return "whether you qualify for the fee waiver"
    if d.kind == "welcome_offer":
        return "whether you can get the welcome offer"
    if d.kind == "redemption_style":
        return "how you use your points"
    return "how many extra cards you get"


def _depends_on(session: Session, answers: Answers) -> str | None:
    """The unknown whose answer would move the value most, for a "depends" verdict."""
    swings = driver_swings(session.card, session.model, answers, session.today)
    if not swings:
        return None
    biggest = max(swings, key=lambda s: s.size)
    return _unknown_phrase(session, biggest.driver) if biggest.size > 0 else None


def _unsure_note(session: Session, d: Driver) -> str:
    """The label for a driver answered "not sure" twice (or once, where there is no follow-up)."""
    r = d.plausible_range
    if d.kind == "welcome_offer":
        return "You weren't sure, so the welcome bonus isn't counted."
    if d.kind == "perk_use":
        names = {p.id: p.name for p in session.card.perks}
        return f"You weren't sure, so this counts {names.get(d.ref or '', d.ref)} as not used."
    if d.kind == "fee_waiver":
        conditions = {w.id: w.condition for w in session.card.card_fee.waivers}
        condition = conditions.get(d.ref or "", d.ref)
        return f"You weren't sure, so this counts the fee waiver ({condition}) as not met."
    if d.kind == "carried_balance":
        return (
            f"{_label(session, d)}: You weren't sure, so this assumes you pay your balance in "
            "full each month."
        )
    if r.unit == "cents_per_point":
        what = f"the middle value, {number_text(r.typical)} cents a point"
    elif r.unit == "cards":
        what = f"{int(r.typical)} extra cards"
    else:
        what = f"a typical {money_text(r.typical)}{_A_MONTH[r.unit]}"
    return f"{_label(session, d)}: You weren't sure, so this uses {what}."


EVERYDAY = "spend:everything_else"
_A_MONTH = {"dollars_per_month": " a month", "dollars": ""}


def fill_ins(session: Session) -> tuple[dict[str, Decimal], list[str]]:
    """A value for every driver, with one note per estimated driver, in value-model order.

    A bracket answer is known (its value is the bracket's), noted as rough. A final "not sure"
    uses the typical value (yes/no as no), noted as such. Every driver is asked, so a driver
    with neither an answer nor a "not sure" is an error."""
    values: dict[str, Decimal] = {}
    notes: list[str] = []
    for d in session.model.drivers:
        if d.id in session.answers.known:
            values[d.id] = session.answers.known[d.id]
            if d.id in session.rough:
                b = session.rough[d.id]
                notes.append(
                    f"{_label(session, d)}: You said roughly {b.label}"
                    f"{_A_MONTH[d.plausible_range.unit]}, so this uses {money_text(b.uses)}."
                )
            continue
        if d.id not in session.answers.dont_know:
            raise AgentError(f"unanswered driver {d.id}: every question must be asked first.")
        values[d.id] = Decimal(0) if d.kind in YES_NO_KINDS else d.plausible_range.typical
        notes.append(_unsure_note(session, d))
    _add_folded_foreign(session, values, notes)
    return values, notes


def _add_folded_foreign(session: Session, values: dict[str, Decimal], notes: list[str]) -> None:
    """The everything-else note also names the foreign spending the table adds to that line."""
    if not foreign_folded(session.card):
        return
    everyday = next((d for d in session.model.drivers if d.id == EVERYDAY), None)
    foreign = sum(
        (values[d.id] for d in session.model.drivers if d.kind == "foreign_spend"), Decimal(0)
    )
    if everyday is None or foreign <= 0:
        return
    prefix = f"{_label(session, everyday)}: "
    for i, note in enumerate(notes):
        if note.startswith(prefix):
            notes[i] = (
                f"{note} The table line also includes {money_text(foreign)} a month of "
                "foreign spending."
            )


def _estimates(session: Session, line_keys: list[str]) -> dict[str, str]:
    """Breakdown line key -> "typical" if it uses a "not sure" answer, else "rough" if it uses a
    bracket answer. Lines built only from exact answers and card terms are left out."""
    estimates = {}
    for key in line_keys:
        needs = line_drivers(session.card, session.model, key) or set()
        if needs & session.answers.dont_know:
            estimates[key] = "typical"
        elif needs & set(session.rough):
            estimates[key] = "rough"
    return estimates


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
    profile = profile_for(model, values)
    breakdown = calculate(card, profile, today)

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
    facts = SummaryFacts(
        monthly_spend=profile.total_monthly_spend,
        cents_per_point=(
            point_values(card, profile).mid * 100 if card.points_program is not None else None
        ),
        depends_on=_depends_on(session, answers) if result["verdict"] == "depends" else None,
        estimates=_estimates(session, [line.key for line in breakdown.lines]),
    )
    result["summary"] = build_summary(result, facts)
    return result
