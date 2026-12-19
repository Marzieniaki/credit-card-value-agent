"""The calculator's input (a person's spending) and output (the card's value for them).

The rules behind every number are in docs/superpowers/specs/2026-12-11-calculator-design.md.
"""

from decimal import Decimal
from fractions import Fraction
from math import floor
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ccva.cards import Freshness
from ccva.cards.schema import Category

NonNegative = Annotated[Decimal, Field(ge=0)]
Level = Literal["low", "mid", "high"]


def round_cents(amount: Decimal | Fraction | int) -> Decimal:
    """Round to cents, halves away from zero, with no drift: the maths is exact first.

    The result never shows as -0.00.
    """
    exact = Fraction(amount)
    cents = floor(abs(exact) * 100 + Fraction(1, 2))
    if exact < 0:
        cents = -cents
    return Decimal(cents).scaleb(-2) + 0


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SpendingProfile(_Frozen):
    """What we know about one person. Spending is a monthly average, the same every month."""

    monthly_spend: dict[Category, NonNegative] = {}
    carried_balance: NonNegative = Decimal(0)
    perks_used: frozenset[str] = frozenset()
    fee_waivers_met: frozenset[str] = frozenset()
    additional_cards: Annotated[int, Field(ge=0)] = 0
    redemption_style: Level | None = None
    welcome_offer_eligible: bool = True

    def spend(self, category: Category) -> Decimal:
        """Monthly spend in one category; 0 if not given."""
        return self.monthly_spend.get(category, Decimal(0))

    @property
    def total_monthly_spend(self) -> Decimal:
        return sum(self.monthly_spend.values(), Decimal(0))


class MoneyRange(_Frozen):
    """An amount at our low, middle and high assumptions."""

    low: Decimal
    mid: Decimal
    high: Decimal

    @classmethod
    def flat(cls, amount: Decimal) -> "MoneyRange":
        """The same amount at all three levels."""
        return cls(low=amount, mid=amount, high=amount)

    def __add__(self, other: "MoneyRange") -> "MoneyRange":
        return MoneyRange(
            low=self.low + other.low, mid=self.mid + other.mid, high=self.high + other.high
        )


class BreakdownLine(_Frozen):
    """One row of the result table."""

    key: str
    label: str
    kind: Literal["earn", "intro", "bonus", "perk", "fee", "fx_fee", "interest"]
    year1: MoneyRange
    year2_plus: MoneyRange
    basis: Literal["card_term", "user_given", "assumption"]
    note: str = ""
    working: str = ""  # the year 2+ sum in words, e.g. "$500 a month × 12 × 2% = $120"


class BreakEven(_Frozen):
    """Monthly spend at which year 2+ value is zero, at low/mid/high point values.

    None means the card never breaks even for this spending mix.
    """

    low: Decimal | None
    mid: Decimal | None
    high: Decimal | None


class ValueResult(_Frozen):
    card_id: str
    year1: MoneyRange
    year2_plus: MoneyRange
    lines: list[BreakdownLine]
    break_even: BreakEven
    value_without_perks: MoneyRange
    assumptions: list[str]
    freshness: Freshness
