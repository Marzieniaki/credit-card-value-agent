"""Yearly reward units from spending: rules R1–R5 of the calculator design.

A reward unit is a point on a points card and a dollar on a cash-back card.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from ccva.calculator.models import MoneyRange, SpendingProfile
from ccva.cards.schema import Cap, CardRecord, Category, EarnRule, RateUnit

ZERO = Decimal(0)
MONTHS = Decimal(12)


@dataclass(frozen=True)
class EarnLine:
    key: str
    label: str
    units: Decimal


def _per_dollar(rate: Decimal, unit: RateUnit) -> Decimal:
    """Reward units earned for one dollar of spending."""
    return rate / 100 if unit == "percent" else rate


def _label(category: str) -> str:
    return category.replace("_", " ").capitalize()


def _split_at_cap(amount: Decimal, cap: Decimal, rate: Decimal, after: Decimal) -> Decimal:
    """Units on `amount` when the first `cap` dollars earn `rate` and the rest earn `after`."""
    return min(amount, cap) * rate + max(amount - cap, ZERO) * after


def _rule_units(rule: EarnRule, monthly: Decimal) -> Decimal:
    """Yearly units for one rule on its monthly spend, with its own cap (R2)."""
    rate = _per_dollar(rule.rate, rule.rate_unit)
    if rule.cap is None:
        return monthly * MONTHS * rate
    after = _per_dollar(rule.rate_after_cap, rule.rate_unit)
    if rule.cap.period == "monthly":
        return _split_at_cap(monthly, rule.cap.amount, rate, after) * MONTHS
    return _split_at_cap(monthly * MONTHS, rule.cap.amount, rate, after)


def _rule_for(card: CardRecord, category: Category) -> EarnRule:
    """The earn rule R1 picks for a category: its own rule, otherwise everything_else."""
    rules = {rule.category: rule for rule in card.earn_rules}
    return rules.get(category, rules["everything_else"])


def _spend_by_rule(
    card: CardRecord, monthly_spend: Mapping[Category, Decimal]
) -> dict[str, Decimal]:
    """Monthly spend gathered under the rule each category uses (R1)."""
    totals = {rule.category: ZERO for rule in card.earn_rules}
    for category, amount in monthly_spend.items():
        totals[_rule_for(card, category).category] += amount
    return totals


def annual_earn(card: CardRecord, monthly_spend: Mapping[Category, Decimal]) -> list[EarnLine]:
    """One line of yearly reward units per earn rule, in the card's order."""
    totals = _spend_by_rule(card, monthly_spend)
    return [
        EarnLine(rule.category, _label(rule.category), _rule_units(rule, totals[rule.category]))
        for rule in card.earn_rules
    ]


def normal_rate(
    card: CardRecord, category: Category, monthly_spend: Mapping[Category, Decimal]
) -> Decimal:
    """Units per dollar, before any cap, for the rule R1 picks for `category`."""
    rule = _rule_for(card, category)
    return _per_dollar(rule.rate, rule.rate_unit)


def point_values(card: CardRecord, profile: SpendingProfile) -> MoneyRange:
    """Dollars per reward unit at low / mid / high (R5)."""
    if card.points_program is None:
        return MoneyRange.flat(Decimal(1))
    cents = card.points_program.cents_per_point
    if profile.redemption_style is not None:
        return MoneyRange.flat(getattr(cents, profile.redemption_style) / 100)
    return MoneyRange(low=cents.low / 100, mid=cents.mid / 100, high=cents.high / 100)


def _bend_point(cap: Cap, share: Decimal) -> Decimal | None:
    """Total monthly spend at which a cap on `share` of the spending starts to bind."""
    if share <= 0:
        return None
    monthly_cap = cap.amount if cap.period == "monthly" else cap.amount / MONTHS
    return monthly_cap / share


def cap_bend_points(card: CardRecord, mix: Mapping[Category, Decimal]) -> list[Decimal]:
    """Total monthly spend values where a cap starts to bind, for spend shares `mix`."""
    shares = _spend_by_rule(card, mix)
    points = set()
    for rule in card.earn_rules:
        if rule.cap is not None:
            point = _bend_point(rule.cap, shares[rule.category])
            if point is not None:
                points.add(point)
    return sorted(points)
