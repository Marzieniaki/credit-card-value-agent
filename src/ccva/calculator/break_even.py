"""Break-even: the monthly spend at which year 2+ net value is zero, keeping the spending mix.

Year 2+ value is a piecewise linear function of total monthly spend T: straight lines that
bend only where a cap starts to bind. So we check the value at each bend point and solve
the one straight piece where it turns from negative to zero or more.
"""

from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction

from ccva.calculator.costs import cost_lines, perk_lines
from ccva.calculator.earn import annual_earn, cap_bend_points, point_values
from ccva.calculator.models import BreakEven, Level, SpendingProfile, round_cents
from ccva.cards.schema import CardRecord, Category

ZERO = Fraction(0)
NO_SPENDING_MIX: dict[Category, Fraction] = {"everything_else": Fraction(1)}


def spending_mix(profile: SpendingProfile) -> dict[Category, Fraction]:
    """Each category's share of total spend; all everything_else when there is no spend."""
    total = Fraction(profile.total_monthly_spend)
    if total == 0:
        return dict(NO_SPENDING_MIX)
    return {c: Fraction(amount) / total for c, amount in profile.monthly_spend.items()}


def _net(
    card: CardRecord,
    profile: SpendingProfile,
    mix: Mapping[Category, Fraction],
    total: Fraction,
    level: Level,
) -> Fraction:
    """Exact year 2+ net value when total monthly spend is `total`, split by `mix`.

    Perks, fees, extra cards and interest do not depend on spend; the FX fee grows with it.
    """
    spend = {category: share * total for category, share in mix.items()}
    units = sum((line.units for line in annual_earn(card, spend)), ZERO)
    value = units * Fraction(getattr(point_values(card, profile), level))
    perks = perk_lines(card, profile)
    value += sum((Fraction(getattr(line.year2_plus, level)) for line in perks), ZERO)
    no_spend = profile.model_copy(update={"monthly_spend": {}})
    value += sum((Fraction(line.year2_plus) for line in cost_lines(card, no_spend)), ZERO)
    fx_rate = Fraction(card.fees.fx_fee_percent) / 100
    return value - 12 * spend.get("foreign_currency", ZERO) * fx_rate


def _solve(card: CardRecord, profile: SpendingProfile, level: Level) -> Fraction | None:
    mix = spending_mix(profile)
    points = sorted({ZERO, *cap_bend_points(card, mix)})

    def net(total: Fraction) -> Fraction:
        return _net(card, profile, mix, total, level)

    if net(ZERO) >= 0:
        return ZERO
    for a, b in zip(points, points[1:], strict=False):
        net_a, net_b = net(a), net(b)
        if net_b >= 0:
            return a - net_a * (b - a) / (net_b - net_a)
    last = points[-1]
    net_last = net(last)
    slope = net(last + 1) - net_last
    if slope <= 0:
        return None
    return last - net_last / slope


def _round(value: Fraction | None) -> Decimal | None:
    return None if value is None else round_cents(value)


def break_even(card: CardRecord, profile: SpendingProfile) -> BreakEven:
    """Monthly spend where year 2+ value is zero, at low / mid / high point values."""
    return BreakEven(
        **{level: _round(_solve(card, profile, level)) for level in ("low", "mid", "high")}
    )
