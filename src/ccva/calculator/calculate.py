"""calculate(): one card's value for one person, as a breakdown with year 1 and year 2+ totals.

Every line is rounded to cents (R12) before it is added up, so the table always adds up.
"""

from datetime import date
from decimal import Decimal
from fractions import Fraction

from ccva.calculator.break_even import break_even
from ccva.calculator.costs import CostLine, cost_lines, perk_lines
from ccva.calculator.earn import annual_earn, point_values
from ccva.calculator.models import (
    BreakdownLine,
    MoneyRange,
    SpendingProfile,
    ValueResult,
    round_cents,
)
from ccva.calculator.money_text import money_text, number_text
from ccva.calculator.offers import OfferLine, bonus_lines, intro_lines
from ccva.cards import freshness
from ccva.cards.schema import CardRecord

ZERO_RANGE = MoneyRange.flat(Decimal("0.00"))

ASSUME_EVEN = (
    "Assumes spending is spread evenly through the year, with no seasonal or one-off big purchases."
)
ASSUME_ELIGIBLE = "Assumes you are eligible for the welcome offer (for example, a new customer)."
ASSUME_FIRST_MONTH = (
    "Assumes the monthly fee is charged from the first month; if the card gives the first "
    "month free, year 1 is one month's fee better than shown."
)
ASSUME_NO_SPENDING = (
    "Because no spending was given, the break-even assumes all spending is everyday purchases "
    "(the everything-else rate)."
)
ASSUME_PERKS = "Perk values assume each counted perk is available every year."
ASSUME_EXTRA_CARDS = (
    "Assumes the first-year fee waiver covers the main card only, so extra cards are "
    "charged from year 1."
)
ASSUME_INTRO_CAPS = (
    "Spending during an intro rate still counts toward the card's normal caps (a simplification)."
)


def _round(amount: Decimal | Fraction) -> Decimal:
    return round_cents(amount)


def _round_range(value: MoneyRange) -> MoneyRange:
    return MoneyRange(low=_round(value.low), mid=_round(value.mid), high=_round(value.high))


def _value(units: Fraction, per_unit: MoneyRange) -> MoneyRange:
    """Units times the value of one unit, each level rounded once from the exact amount."""
    return MoneyRange(
        low=_round(units * Fraction(per_unit.low)),
        mid=_round(units * Fraction(per_unit.mid)),
        high=_round(units * Fraction(per_unit.high)),
    )


def _offer_line(offer: OfferLine, per_point: MoneyRange) -> BreakdownLine:
    per_unit = per_point if offer.is_points else MoneyRange.flat(Decimal(1))
    return BreakdownLine(
        key=offer.key,
        label=offer.label,
        kind=offer.kind,
        year1=_value(offer.units, per_unit),
        year2_plus=ZERO_RANGE,
        basis="card_term",
        note=offer.note,
    )


def _cost_line(cost: CostLine) -> BreakdownLine:
    return BreakdownLine(
        key=cost.key,
        label=cost.label,
        kind=cost.kind,
        year1=MoneyRange.flat(_round(cost.year1)),
        year2_plus=MoneyRange.flat(_round(cost.year2_plus)),
        basis=cost.basis,
        note=cost.note,
        working=cost.working,
    )


def _total(lines: list[BreakdownLine], year: str) -> MoneyRange:
    total = ZERO_RANGE
    for line in lines:
        total = total + getattr(line, year)
    return total


def _intro_meets_a_cap(card: CardRecord) -> bool:
    """True if a `replaces` intro rate covers a category that also has a normal cap."""
    capped = {rule.category for rule in card.earn_rules if rule.cap is not None}
    capped |= {category for shared in card.shared_caps for category in shared.categories}
    for intro in card.intro_rates:
        if intro.stacking != "replaces":
            continue
        covered = set(intro.categories) if intro.categories != "all" else capped
        if covered & capped:
            return True
    return False


def _assumptions(
    card: CardRecord, profile: SpendingProfile, offers: list[OfferLine], perks: list
) -> list[str]:
    assumptions = []
    if card.points_program is not None:
        cents = card.points_program.cents_per_point
        assumptions.append(
            f"Points are turned into dollars at our point values: {cents.low} / {cents.mid} / "
            f"{cents.high} cents each (low / mid / high). How we chose them: "
            f"{card.points_program.valuation_basis.strip().rstrip('.')}."
        )
    if any(offer.units > 0 for offer in offers):
        assumptions.append(ASSUME_ELIGIBLE)
    if card.card_fee.period == "monthly":
        assumptions.append(ASSUME_FIRST_MONTH)
    if perks:
        assumptions.append(ASSUME_PERKS)
    if profile.additional_cards > 0 and card.card_fee.first_year_waived:
        assumptions.append(ASSUME_EXTRA_CARDS)
    if _intro_meets_a_cap(card):
        assumptions.append(ASSUME_INTRO_CAPS)
    if profile.total_monthly_spend == 0:
        assumptions.append(ASSUME_NO_SPENDING)
    assumptions.append(ASSUME_EVEN)
    return assumptions


def calculate(card: CardRecord, profile: SpendingProfile, today: date) -> ValueResult:
    """The card's value for this person, in year 1 and in each year after (rules R1–R12)."""
    per_point = point_values(card, profile)
    points = card.reward_type == "points"

    lines = []
    for earn in annual_earn(card, profile.monthly_spend):
        value = _value(earn.units, per_point)
        working = earn.working
        if points and working:
            cents = number_text(per_point.mid * 100)
            working += f" × {cents}¢ = {money_text(value.mid)}"
        lines.append(
            BreakdownLine(
                key=earn.key,
                label=earn.label,
                kind="earn",
                year1=value,
                year2_plus=value,
                basis="card_term",
                note=f"{round(earn.units):,} points a year." if points else "",
                working=working,
            )
        )
    offers = intro_lines(card, profile, today) + bonus_lines(card, profile, today)
    lines += [_offer_line(offer, per_point) for offer in offers]
    perks = perk_lines(card, profile)
    lines += [
        line.model_copy(
            update={"year1": _round_range(line.year1), "year2_plus": _round_range(line.year2_plus)}
        )
        for line in perks
    ]
    lines += [_cost_line(cost) for cost in cost_lines(card, profile)]

    return ValueResult(
        card_id=card.id,
        year1=_total(lines, "year1"),
        year2_plus=_total(lines, "year2_plus"),
        lines=lines,
        break_even=break_even(card, profile),
        value_without_perks=_total([line for line in lines if line.kind != "perk"], "year2_plus"),
        assumptions=_assumptions(card, profile, offers, perks),
        freshness=freshness(card, today),
    )
