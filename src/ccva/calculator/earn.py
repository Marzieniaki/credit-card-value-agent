"""Yearly reward units from spending: rules R1–R5 of the calculator design.

A reward unit is a point on a points card and a dollar on a cash-back card.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from ccva.calculator.models import MoneyRange, SpendingProfile
from ccva.cards.schema import CardRecord, Category, CategoryChoice, EarnRule, RateUnit, SharedCap

ZERO = Decimal(0)
MONTHS = Decimal(12)
EVERYTHING_ELSE = "everything_else"

# Earn rules and chosen categories both carry a rate, an optional cap and a rate after it.
Rated = EarnRule | CategoryChoice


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


def _rule_units(rule: Rated, monthly: Decimal) -> Decimal:
    """Yearly units for one rule on its monthly spend, with its own cap (R2)."""
    rate = _per_dollar(rule.rate, rule.rate_unit)
    if rule.cap is None:
        return monthly * MONTHS * rate
    after = _per_dollar(rule.rate_after_cap, rule.rate_unit)
    if rule.cap.period == "monthly":
        return _split_at_cap(monthly, rule.cap.amount, rate, after) * MONTHS
    return _split_at_cap(monthly * MONTHS, rule.cap.amount, rate, after)


def _rules(card: CardRecord) -> dict[str, EarnRule]:
    return {rule.category: rule for rule in card.earn_rules}


def _picked(
    card: CardRecord, monthly_spend: Mapping[Category, Decimal]
) -> dict[Category, CategoryChoice]:
    """The chosen categories that gain the most over everything_else (R4).

    Ties keep the order of `options`, because the sort is stable.
    """
    fallback = _rules(card)[EVERYTHING_ELSE]
    picked: dict[Category, CategoryChoice] = {}
    for choice in card.chosen_categories:
        options = [option for option in choice.options if option not in picked]

        def gain(option: Category, choice: CategoryChoice = choice) -> Decimal:
            amount = monthly_spend.get(option, ZERO)
            return _rule_units(choice, amount) - _rule_units(fallback, amount)

        for option in sorted(options, key=lambda option: -gain(option))[: choice.choose]:
            picked[option] = choice
    return picked


def _spend_by_rule(
    card: CardRecord,
    monthly_spend: Mapping[Category, Decimal],
    picked: Mapping[Category, CategoryChoice],
) -> dict[str, Decimal]:
    """Monthly spend gathered under each earn rule; picked chosen categories are left out (R1)."""
    rules = _rules(card)
    totals = dict.fromkeys(rules, ZERO)
    for category, amount in monthly_spend.items():
        if category in rules:
            totals[category] += amount
        elif category not in picked:
            totals[EVERYTHING_ELSE] += amount
    return totals


def _shared_units(
    shared: SharedCap, rules: Mapping[str, EarnRule], totals: Mapping[str, Decimal]
) -> dict[str, Decimal]:
    """Yearly units for the categories under one shared cap (R3).

    The capped amount is split in proportion to each category's spend, and each part
    earns its own rule's rate; spending above the cap earns the shared rate_after_cap.
    """
    per_year = shared.period == "annual"
    amounts = {c: totals[c] * MONTHS if per_year else totals[c] for c in shared.categories}
    combined = sum(amounts.values(), ZERO)
    units = {}
    for category, amount in amounts.items():
        rule = rules[category]
        rate = _per_dollar(rule.rate, rule.rate_unit)
        after = _per_dollar(shared.rate_after_cap, rule.rate_unit)
        in_cap = amount * min(combined, shared.amount) / combined if combined else ZERO
        earned = in_cap * rate + (amount - in_cap) * after
        units[category] = earned if per_year else earned * MONTHS
    return units


def annual_earn(card: CardRecord, monthly_spend: Mapping[Category, Decimal]) -> list[EarnLine]:
    """Yearly reward units: one line per earn rule in the card's order, then one per
    picked chosen category, keyed `chosen:<category>`."""
    rules = _rules(card)
    picked = _picked(card, monthly_spend)
    totals = _spend_by_rule(card, monthly_spend, picked)
    units = {category: _rule_units(rule, totals[category]) for category, rule in rules.items()}
    for shared in card.shared_caps:
        units.update(_shared_units(shared, rules, totals))
    lines = [EarnLine(c, _label(c), units[c]) for c in rules]
    lines += [
        EarnLine(
            f"chosen:{category}",
            f"{_label(category)} (chosen category)",
            _rule_units(choice, monthly_spend.get(category, ZERO)),
        )
        for category, choice in picked.items()
    ]
    return lines


def normal_rate(
    card: CardRecord, category: Category, monthly_spend: Mapping[Category, Decimal]
) -> Decimal:
    """Units per dollar, before any cap, for the rule R1 picks for `category`."""
    rules = _rules(card)
    rule: Rated = rules.get(category) or _picked(card, monthly_spend).get(
        category, rules[EVERYTHING_ELSE]
    )
    return _per_dollar(rule.rate, rule.rate_unit)


def point_values(card: CardRecord, profile: SpendingProfile) -> MoneyRange:
    """Dollars per reward unit at low / mid / high (R5)."""
    if card.points_program is None:
        return MoneyRange.flat(Decimal(1))
    cents = card.points_program.cents_per_point
    if profile.redemption_style is not None:
        return MoneyRange.flat(getattr(cents, profile.redemption_style) / 100)
    return MoneyRange(low=cents.low / 100, mid=cents.mid / 100, high=cents.high / 100)


def _bend_point(amount: Decimal, period: str, share: Decimal) -> Decimal | None:
    """Total monthly spend at which a cap on `share` of the spending starts to bind."""
    if share <= 0:
        return None
    monthly_cap = amount if period == "monthly" else amount / MONTHS
    return monthly_cap / share


def cap_bend_points(card: CardRecord, mix: Mapping[Category, Decimal]) -> list[Decimal]:
    """Total monthly spend values where a cap starts to bind, for spend shares `mix`.

    Covers single-rule caps, shared caps and caps on picked chosen categories.
    """
    picked = _picked(card, mix)
    shares = _spend_by_rule(card, mix, picked)
    candidates = [
        (rule.cap.amount, rule.cap.period, shares[rule.category])
        for rule in card.earn_rules
        if rule.cap is not None
    ]
    candidates += [
        (shared.amount, shared.period, sum((shares[c] for c in shared.categories), ZERO))
        for shared in card.shared_caps
    ]
    candidates += [
        (choice.cap.amount, choice.cap.period, mix.get(category, ZERO))
        for category, choice in picked.items()
        if choice.cap is not None
    ]
    points = {_bend_point(amount, period, share) for amount, period, share in candidates}
    return sorted(point for point in points if point is not None)
