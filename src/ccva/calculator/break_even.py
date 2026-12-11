"""Break-even: the monthly spend at which year 2+ net value is zero, keeping the spending mix.

Year 2+ value is a piecewise linear function of total monthly spend T: straight lines that
bend only where a cap starts to bind. So we check the value at each bend point and solve
the one straight piece where it turns from negative to zero or more.
"""

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

from ccva.calculator.costs import cost_lines, perk_lines
from ccva.calculator.earn import annual_earn, cap_bend_points, point_values
from ccva.calculator.models import BreakEven, Level, SpendingProfile
from ccva.cards.schema import CardRecord, Category

ZERO = Decimal(0)
CENT = Decimal("0.01")
NO_SPENDING_MIX: dict[Category, Decimal] = {"everything_else": Decimal(1)}


def spending_mix(profile: SpendingProfile) -> dict[Category, Decimal]:
    """Each category's share of total spend; all everything_else when there is no spend."""
    total = profile.total_monthly_spend
    if total == 0:
        return dict(NO_SPENDING_MIX)
    return {category: amount / total for category, amount in profile.monthly_spend.items()}


def _net(
    card: CardRecord,
    profile: SpendingProfile,
    mix: Mapping[Category, Decimal],
    total: Decimal,
    level: Level,
) -> Decimal:
    """Unrounded year 2+ net value when total monthly spend is `total`, split by `mix`."""
    scaled = profile.model_copy(
        update={"monthly_spend": {category: share * total for category, share in mix.items()}}
    )
    units = sum((line.units for line in annual_earn(card, scaled.monthly_spend)), ZERO)
    value = units * getattr(point_values(card, profile), level)
    value += sum((getattr(line.year2_plus, level) for line in perk_lines(card, profile)), ZERO)
    value += sum((line.year2_plus for line in cost_lines(card, scaled)), ZERO)
    return value


def _solve(card: CardRecord, profile: SpendingProfile, level: Level) -> Decimal | None:
    mix = spending_mix(profile)
    points = sorted({ZERO, *cap_bend_points(card, mix)})

    def net(total: Decimal) -> Decimal:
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


def _round(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(CENT, rounding=ROUND_HALF_UP)


def break_even(card: CardRecord, profile: SpendingProfile) -> BreakEven:
    """Monthly spend where year 2+ value is zero, at low / mid / high point values."""
    return BreakEven(
        **{level: _round(_solve(card, profile, level)) for level in ("low", "mid", "high")}
    )
