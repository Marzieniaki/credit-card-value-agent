"""Yearly reward units from spending: rules R1–R5 of the calculator design.

A reward unit is a point on a points card and a dollar on a cash-back card.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from ccva.calculator.models import MoneyRange, SpendingProfile
from ccva.calculator.money_text import money_text, number_text
from ccva.cards.schema import CardRecord, Category, CategoryChoice, EarnRule, RateUnit, SharedCap

# All earning maths uses exact fractions, so a split like 1/3 of a cap never drifts;
# calculate() rounds once, to cents, at the end.
ZERO = Fraction(0)
MONTHS = Fraction(12)
EVERYTHING_ELSE = "everything_else"

# Earn rules and chosen categories both carry a rate, an optional cap and a rate after it.
Rated = EarnRule | CategoryChoice
Amount = Decimal | Fraction
Spend = Mapping[Category, Amount]


@dataclass(frozen=True)
class EarnLine:
    key: str
    label: str
    units: Fraction
    working: str = ""  # how `units` was worked out, in words; "" when nothing was spent


def per_dollar(rate: Decimal, unit: RateUnit) -> Fraction:
    """Reward units earned for one dollar of spending."""
    return Fraction(rate) / 100 if unit == "percent" else Fraction(rate)


def _label(category: str) -> str:
    return category.replace("_", " ").capitalize()


def _split_at_cap(amount: Fraction, cap: Fraction, rate: Fraction, after: Fraction) -> Fraction:
    """Units on `amount` when the first `cap` dollars earn `rate` and the rest earn `after`."""
    return min(amount, cap) * rate + max(amount - cap, ZERO) * after


def _rule_units(rule: Rated, monthly: Amount) -> Fraction:
    """Yearly units for one rule on its monthly spend, with its own cap (R2)."""
    monthly = Fraction(monthly)
    rate = per_dollar(rule.rate, rule.rate_unit)
    if rule.cap is None:
        return monthly * MONTHS * rate
    cap = Fraction(rule.cap.amount)
    after = per_dollar(rule.rate_after_cap, rule.rate_unit)
    if rule.cap.period == "monthly":
        return _split_at_cap(monthly, cap, rate, after) * MONTHS
    return _split_at_cap(monthly * MONTHS, cap, rate, after)


def _rules(card: CardRecord) -> dict[str, EarnRule]:
    return {rule.category: rule for rule in card.earn_rules}


def _gain(choice: CategoryChoice, fallback: EarnRule, amount: Amount) -> Fraction:
    """Extra yearly units from picking a category, over leaving it in everything_else."""
    return _rule_units(choice, amount) - _rule_units(fallback, amount)


def _picked(card: CardRecord, monthly_spend: Spend) -> dict[Category, CategoryChoice]:
    """The chosen categories that gain the most over everything_else (R4).

    Ties keep the order of `options`, because the sort is stable.
    """
    fallback = _rules(card)[EVERYTHING_ELSE]
    picked: dict[Category, CategoryChoice] = {}
    for choice in card.chosen_categories:
        options = [option for option in choice.options if option not in picked]

        def gain(option: Category, choice: CategoryChoice = choice) -> Fraction:
            return _gain(choice, fallback, monthly_spend.get(option, ZERO))

        for option in sorted(options, key=lambda option: -gain(option))[: choice.choose]:
            picked[option] = choice
    return picked


def _spend_by_rule(
    card: CardRecord,
    monthly_spend: Spend,
    picked: Mapping[Category, CategoryChoice],
) -> dict[str, Fraction]:
    """Monthly spend gathered under each earn rule; picked chosen categories are left out (R1)."""
    rules = _rules(card)
    totals = dict.fromkeys(rules, ZERO)
    for category, amount in monthly_spend.items():
        if category in rules:
            totals[category] += Fraction(amount)
        elif category not in picked:
            totals[EVERYTHING_ELSE] += Fraction(amount)
    return totals


def _shared_units(
    shared: SharedCap, rules: Mapping[str, EarnRule], totals: Mapping[str, Fraction]
) -> dict[str, Fraction]:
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
        rate = per_dollar(rule.rate, rule.rate_unit)
        after = per_dollar(shared.rate_after_cap, rule.rate_unit)
        in_cap = amount * min(combined, Fraction(shared.amount)) / combined if combined else ZERO
        earned = in_cap * rate + (amount - in_cap) * after
        units[category] = earned if per_year else earned * MONTHS
    return units


# --- the working: each line's sum in words -------------------------------------------------


def rate_text(rate: Decimal, unit: RateUnit) -> str:
    """ "2%", "1 point per $1", "1.25 points per $1"."""
    if unit == "percent":
        return f"{number_text(rate)}%"
    return f"{number_text(rate)} point{'' if rate == 1 else 's'} per $1"


def units_text(units: Fraction, points: bool) -> str:
    return f"{round(units):,} points" if points else money_text(units)


def _names(categories: list[str]) -> str:
    names = [c.replace("_", " ") for c in categories]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _rule_working(rule: Rated, monthly: Amount, points: bool) -> str:
    monthly = Fraction(monthly)
    if monthly == 0:
        return ""
    each, rate = money_text(monthly), rate_text(rule.rate, rule.rate_unit)
    result = units_text(_rule_units(rule, monthly), points)
    cap = rule.cap
    if cap is not None:
        after = rate_text(rule.rate_after_cap, rule.rate_unit)
        if cap.period == "monthly" and monthly > cap.amount:
            return (
                f"{each} a month: {rate} on the first {money_text(cap.amount)} a month, "
                f"then {after}, × 12 = {result}"
            )
        if cap.period == "annual" and monthly * MONTHS > cap.amount:
            return (
                f"{each} a month × 12 = {money_text(monthly * MONTHS)} a year: {rate} on the "
                f"first {money_text(cap.amount)}, then {after} = {result}"
            )
    return f"{each} a month × 12 × {rate} = {result}"


def _shared_working(
    shared: SharedCap, rule: EarnRule, monthly: Fraction, units: Fraction, points: bool
) -> str:
    if monthly == 0:
        return ""
    period = "a year" if shared.period == "annual" else "a month"
    others = [c for c in shared.categories if c != rule.category]
    return (
        f"{money_text(monthly)} a month × 12 × {rate_text(rule.rate, rule.rate_unit)} "
        f"(up to {money_text(shared.amount)} {period}, a cap shared with {_names(others)}; "
        f"then {rate_text(shared.rate_after_cap, rule.rate_unit)}) = {units_text(units, points)}"
    )


def annual_earn(card: CardRecord, monthly_spend: Spend) -> list[EarnLine]:
    """Yearly reward units: one line per earn rule in the card's order, then one per
    picked chosen category, keyed `chosen:<category>`."""
    rules = _rules(card)
    picked = _picked(card, monthly_spend)
    totals = _spend_by_rule(card, monthly_spend, picked)
    points = card.reward_type == "points"
    units = {category: _rule_units(rule, totals[category]) for category, rule in rules.items()}
    working = {c: _rule_working(rule, totals[c], points) for c, rule in rules.items()}
    for shared in card.shared_caps:
        shared_units = _shared_units(shared, rules, totals)
        units.update(shared_units)
        for c, u in shared_units.items():
            working[c] = _shared_working(shared, rules[c], totals[c], u, points)
    lines = [EarnLine(c, _label(c), units[c], working[c]) for c in rules]
    for category, choice in picked.items():
        amount = monthly_spend.get(category, ZERO)
        lines.append(
            EarnLine(
                f"chosen:{category}",
                f"{_label(category)} (chosen category)",
                _rule_units(choice, amount),
                _rule_working(choice, amount, points),
            )
        )
    return lines


def normal_rate(card: CardRecord, category: Category, monthly_spend: Spend) -> Fraction:
    """Units per dollar, before any cap, for the rule R1 picks for `category`."""
    rules = _rules(card)
    rule: Rated = rules.get(category) or _picked(card, monthly_spend).get(
        category, rules[EVERYTHING_ELSE]
    )
    return per_dollar(rule.rate, rule.rate_unit)


def point_values(card: CardRecord, profile: SpendingProfile) -> MoneyRange:
    """Dollars per reward unit at low / mid / high (R5)."""
    if card.points_program is None:
        return MoneyRange.flat(Decimal(1))
    cents = card.points_program.cents_per_point
    if profile.redemption_style is not None:
        return MoneyRange.flat(getattr(cents, profile.redemption_style) / 100)
    return MoneyRange(low=cents.low / 100, mid=cents.mid / 100, high=cents.high / 100)


def _bend_point(amount: Decimal, period: str, share: Fraction) -> Fraction | None:
    """Total monthly spend at which a cap on `share` of the spending starts to bind."""
    if share <= 0:
        return None
    monthly_cap = Fraction(amount) if period == "monthly" else Fraction(amount) / MONTHS
    return monthly_cap / share


def _cap_bends(
    card: CardRecord, mix: Mapping[Category, Fraction], picked: Mapping[Category, CategoryChoice]
) -> set[Fraction]:
    """Where a cap starts to bind, with the chosen-category picks held fixed."""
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
    return {point for point in points if point is not None}


def _stretches(points: list[Fraction]) -> list[tuple[Fraction, Fraction | None]]:
    """Consecutive pairs of points; the last stretch is open-ended (None)."""
    return list(zip(points, points[1:], strict=False)) + [(points[-1], None)]


def _pick_switches(card: CardRecord, mix: Mapping[Category, Fraction]) -> set[Fraction]:
    """Total spends where the best chosen-category pick can change, and where gains bend.

    Each option's gain is a straight line between its own bend points, so where two
    options' gains cross can be solved exactly, stretch by stretch.
    """
    fallback = _rules(card)[EVERYTHING_ELSE]
    gain_bends: set[Fraction] = set()
    for choice in card.chosen_categories:
        for option in choice.options:
            for capped in (choice, fallback):
                if capped.cap is not None:
                    point = _bend_point(capped.cap.amount, capped.cap.period, mix.get(option, ZERO))
                    if point is not None:
                        gain_bends.add(point)
    points = sorted({ZERO} | gain_bends)
    switches = set(gain_bends)
    for choice in card.chosen_categories:

        def gap(one: Category, two: Category, total: Fraction, choice=choice) -> Fraction:
            return _gain(choice, fallback, mix.get(one, ZERO) * total) - _gain(
                choice, fallback, mix.get(two, ZERO) * total
            )

        for i, one in enumerate(choice.options):
            for two in choice.options[i + 1 :]:
                for start, end in _stretches(points):
                    stop = start + 1 if end is None else end
                    at_start, at_stop = gap(one, two, start), gap(one, two, stop)
                    if at_start == at_stop:
                        continue
                    cross = start + at_start * (stop - start) / (at_start - at_stop)
                    if start < cross and (end is None or cross < end):
                        switches.add(cross)
    return switches


def cap_bend_points(card: CardRecord, mix: Spend) -> list[Fraction]:
    """Total monthly spend values where year 2+ value can change slope, for spend shares `mix`.

    Covers single-rule caps, shared caps, caps on chosen categories, and the points where
    the best chosen-category pick changes. Between two neighbouring points, value is a
    straight line in total spend.
    """
    mix = {category: Fraction(share) for category, share in mix.items()}
    points = sorted({ZERO} | _pick_switches(card, mix))
    bends = set(points)
    for start, end in _stretches(points):
        probe = start + 1 if end is None else (start + end) / 2
        picked = _picked(card, {c: share * probe for c, share in mix.items()})
        bends |= {
            point
            for point in _cap_bends(card, mix, picked)
            if start < point and (end is None or point < end)
        }
    bends.discard(ZERO)
    return sorted(bends)
