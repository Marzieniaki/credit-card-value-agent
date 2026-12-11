"""Welcome offers, year 1 only: sign-up bonus parts (R6) and intro rates (R7).

Units are reward units, as in earn.py. Nothing is rounded here.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from ccva.calculator.earn import normal_rate, per_dollar
from ccva.calculator.models import SpendingProfile
from ccva.cards.schema import CardRecord, Category, IntroRate, SignupBonus

ZERO = Decimal(0)
PERIODS_PER_YEAR = {"weeks": Decimal(52), "months": Decimal(12)}


@dataclass(frozen=True)
class OfferLine:
    key: str
    label: str
    kind: Literal["bonus", "intro"]
    units: Decimal
    is_points: bool
    note: str


def _ended(offer_ends: date | None, today: date) -> bool:
    return offer_ends is not None and offer_ends < today


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def _bonus_units(bonus: SignupBonus, monthly_total: Decimal) -> tuple[Decimal, str]:
    """Units earned by one bonus part, and a note saying whether it was reached and why."""
    window = bonus.window_months
    if bonus.frequency == "each_month":
        if monthly_total >= bonus.min_spend:
            note = (
                f"Bonus reached: {_money(monthly_total)} a month meets the "
                f"{_money(bonus.min_spend)} monthly minimum, for {window} months."
            )
            return bonus.amount * window, note
        note = (
            f"Bonus not reached: {_money(monthly_total)} a month is below the "
            f"{_money(bonus.min_spend)} monthly minimum."
        )
        return ZERO, note
    if bonus.min_spend == 0:
        if monthly_total > 0:
            return bonus.amount, "Bonus reached: earned on your first purchase."
        return ZERO, "Bonus not reached: it needs a first purchase, and no spending was given."
    window_spend = monthly_total * window
    if window_spend >= bonus.min_spend:
        note = (
            f"Bonus reached: {_money(window_spend)} of spending in {window} months meets the "
            f"{_money(bonus.min_spend)} required."
        )
        return bonus.amount, note
    note = (
        f"Bonus not reached: {_money(window_spend)} of spending in {window} months is below "
        f"the {_money(bonus.min_spend)} required."
    )
    return ZERO, note


def bonus_lines(card: CardRecord, profile: SpendingProfile, today: date) -> list[OfferLine]:
    """One line per sign-up bonus part, keyed `bonus:<index>` (R6)."""
    lines = []
    for index, bonus in enumerate(card.signup_bonuses):
        if _ended(bonus.offer_ends, today):
            units, note = ZERO, f"Offer ended on {bonus.offer_ends.isoformat()}; not counted."
        else:
            units, note = _bonus_units(bonus, profile.total_monthly_spend)
        lines.append(
            OfferLine(
                key=f"bonus:{index}",
                label=f"Welcome bonus (part {index + 1})",
                kind="bonus",
                units=units,
                is_points=bonus.unit == "points",
                note=note,
            )
        )
    return lines


def _covered(intro: IntroRate, profile: SpendingProfile) -> list[Category]:
    if intro.categories == "all":
        return list(profile.monthly_spend)
    return list(intro.categories)


def _intro_units(card: CardRecord, intro: IntroRate, profile: SpendingProfile) -> Decimal:
    """Extra units from one intro rate (R7).

    The intro spend is each covered category's yearly spend times the share of the year,
    capped at `spend_cap`; a cap is split in proportion to each category's spend.
    """
    value = Decimal(intro.duration.value)
    per_year = PERIODS_PER_YEAR[intro.duration.unit]
    intro_spend = {c: profile.spend(c) * 12 * value / per_year for c in _covered(intro, profile)}
    total = sum(intro_spend.values(), ZERO)
    if total == 0:
        return ZERO
    capped = total if intro.spend_cap is None else min(total, intro.spend_cap)
    rate = per_dollar(intro.rate, intro.rate_unit)
    extra = ZERO
    for category, amount in intro_spend.items():
        share = amount * capped / total
        if intro.stacking == "adds":
            extra += share * rate
        else:
            extra += share * (rate - normal_rate(card, category, profile.monthly_spend))
    return extra


def _intro_note(intro: IntroRate) -> str:
    unit = "%" if intro.rate_unit == "percent" else " points per dollar"
    how = (
        "extra, on top of the normal rate"
        if intro.stacking == "adds"
        else "instead of the normal rate"
    )
    where = "all purchases" if intro.categories == "all" else ", ".join(intro.categories)
    note = (
        f"{intro.rate}{unit} {how} on {where} for the first "
        f"{intro.duration.value} {intro.duration.unit}"
    )
    if intro.spend_cap is not None:
        note += f", on up to {_money(intro.spend_cap)} of spending"
    return note + "."


def intro_lines(card: CardRecord, profile: SpendingProfile, today: date) -> list[OfferLine]:
    """One line per intro rate, keyed `intro:<index>`; units are the extra earned (R7)."""
    lines = []
    for index, intro in enumerate(card.intro_rates):
        if _ended(intro.offer_ends, today):
            units, note = ZERO, f"Offer ended on {intro.offer_ends.isoformat()}; not counted."
        else:
            units, note = _intro_units(card, intro, profile), _intro_note(intro)
        lines.append(
            OfferLine(
                key=f"intro:{index}",
                label="Intro rate" if len(card.intro_rates) == 1 else f"Intro rate {index + 1}",
                kind="intro",
                units=units,
                is_points=card.reward_type == "points",
                note=note,
            )
        )
    return lines
