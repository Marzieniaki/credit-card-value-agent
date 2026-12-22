"""Turn a value for every driver into a calculator profile, and value it.

Every figure is the calculator's year 2+ value at `mid`: perks count at their midpoint value,
and redemption_style is always set, so points are valued at that level.
"""

from datetime import date
from decimal import Decimal
from fractions import Fraction
from itertools import product
from typing import Literal

from ccva.calculator import SpendingProfile, calculate
from ccva.calculator.models import round_cents
from ccva.cards.schema import CardRecord
from ccva.value_model import ValueModel

YES_NO_KINDS = ("perk_use", "fee_waiver", "welcome_offer")
Year = Literal["year1", "year2_plus"]
Level = Literal["low", "mid", "high"]
_LEVELS = (("low", "low"), ("typical", "mid"), ("high", "high"))


def typical_values(model: ValueModel) -> dict[str, Decimal]:
    """Every driver at its typical value (a chance, for yes/no drivers)."""
    return {d.id: d.plausible_range.typical for d in model.drivers}


def profile_for(model: ValueModel, values: dict[str, Decimal]) -> SpendingProfile:
    """The calculator profile for a value on every driver. Yes/no values must be 0 or 1."""
    spend: dict[str, Decimal] = {}
    perks: set[str] = set()
    waivers: set[str] = set()
    balance = Decimal(0)
    style = None
    extra_cards = 0
    eligible = True
    for d in model.drivers:
        value = values[d.id]
        if d.kind in ("spend_category", "foreign_spend"):
            spend[d.ref] = value
        elif d.kind == "carried_balance":
            balance = value
        elif d.kind in YES_NO_KINDS:
            if value not in (0, 1):
                raise ValueError(f"{d.id}: a profile needs 0 or 1, not {value}")
            if d.kind == "welcome_offer":
                eligible = value == 1
            elif value == 1:
                (perks if d.kind == "perk_use" else waivers).add(d.ref)
        elif d.kind == "redemption_style":
            r = d.plausible_range
            style = next(level for field, level in _LEVELS if getattr(r, field) == value)
        elif d.kind == "additional_cards":
            extra_cards = int(value)
    return SpendingProfile(
        monthly_spend=spend,
        carried_balance=balance,
        perks_used=frozenset(perks),
        fee_waivers_met=frozenset(waivers),
        additional_cards=extra_cards,
        redemption_style=style,
        welcome_offer_eligible=eligible,
    )


def value_at(
    card: CardRecord,
    model: ValueModel,
    values: dict[str, Decimal],
    today: date,
    year: Year = "year2_plus",
    level: Level = "mid",
) -> Decimal:
    """The value for `year` at calculator `level` (default: year 2+ at `mid`). Yes/no drivers
    strictly between 0 and 1 give the expected value over every yes/no combination of them
    (chances independent), rounded once to cents."""
    fractional = [d.id for d in model.drivers if d.kind in YES_NO_KINDS and 0 < values[d.id] < 1]
    total = Fraction(0)
    for combo in product((0, 1), repeat=len(fractional)):
        weight = Fraction(1)
        scenario = dict(values)
        for driver_id, yes in zip(fractional, combo, strict=True):
            chance = Fraction(values[driver_id])
            weight *= chance if yes else 1 - chance
            scenario[driver_id] = Decimal(yes)
        result = getattr(getattr(calculate(card, profile_for(model, scenario), today), year), level)
        total += weight * Fraction(result)
    return round_cents(total)
