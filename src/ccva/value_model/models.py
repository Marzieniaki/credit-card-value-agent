"""Pydantic shapes for a value model: a list of drivers, each with a question and a range."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

Kind = Literal[
    "spend_category",
    "foreign_spend",
    "carried_balance",
    "perk_use",
    "fee_waiver",
    "welcome_offer",
    "redemption_style",
    "additional_cards",
]
Unit = Literal["dollars_per_month", "dollars", "chance", "cents_per_point", "cards"]


class ValueModelError(ValueError):
    """A value model broke a rule. The message names the card and the rule."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Range(_Strict):
    """A plausible low, typical and high answer, in one unit."""

    low: Decimal
    typical: Decimal
    high: Decimal
    unit: Unit

    @model_validator(mode="after")
    def _check_order(self) -> "Range":
        if not self.low <= self.typical <= self.high:
            raise ValueError("range must satisfy low <= typical <= high")
        return self


class Driver(_Strict):
    """One unknown about the person. `question` is blank until Claude words it."""

    id: str
    kind: Kind
    ref: str | None
    question: str
    plausible_range: Range


class ValueModel(_Strict):
    card_id: str
    card_last_verified: date
    drivers: list[Driver]
