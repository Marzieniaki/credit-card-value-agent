"""Pydantic models for a card record. The rules are documented in docs/DATA.md.

Every model forbids unknown fields (rule 1), so a typo in a field name is an error,
not silently ignored data. Numbers are Decimal so money is exact.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal[
    "grocery",
    "dining",
    "gas",
    "transit",
    "travel",
    "recurring_bills",
    "drugstore",
    "entertainment",
    "streaming",
    "foreign_currency",
    "everything_else",
]

NonNegative = Annotated[Decimal, Field(ge=0)]

# Rule 5 limits.
MAX_RATE = {"points_per_dollar": Decimal(20), "percent": Decimal(10)}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(_Strict):
    url: Annotated[str, Field(pattern=r"^https://", description="must use https (rule 9)")]
    retrieved: date


class AnnualFee(_Strict):
    primary: Annotated[Decimal, Field(ge=0, le=2000)]
    additional_card: Annotated[Decimal, Field(ge=0, le=2000)]
    first_year_waived: bool


class Cap(_Strict):
    amount: Annotated[Decimal, Field(gt=0)]
    period: Literal["monthly", "annual"]


class EarnRule(_Strict):
    category: Category
    rate: NonNegative
    rate_unit: Literal["points_per_dollar", "percent"]
    cap: Cap | None
    rate_after_cap: NonNegative | None

    @model_validator(mode="after")
    def _check_rates(self) -> "EarnRule":
        limit = MAX_RATE[self.rate_unit]
        for name, value in (("rate", self.rate), ("rate_after_cap", self.rate_after_cap)):
            if value is not None and value > limit:
                raise ValueError(f"{name} {value} is above the {limit} limit for {self.rate_unit}")
        if self.cap is not None and self.rate_after_cap is None:
            raise ValueError("rate_after_cap is required when a cap is set")
        return self


class PointValues(_Strict):
    """Assumed value of one point, in cents."""

    low: NonNegative
    mid: NonNegative
    high: NonNegative

    @model_validator(mode="after")
    def _check_order(self) -> "PointValues":
        if not self.low <= self.mid <= self.high:
            raise ValueError("cents_per_point must satisfy low <= mid <= high")
        return self


class PointsProgram(_Strict):
    name: str
    cents_per_point: PointValues
    valuation_basis: str


class SignupBonus(_Strict):
    amount: Annotated[Decimal, Field(gt=0)]
    unit: Literal["points", "dollars"]
    min_spend: NonNegative
    window_months: Annotated[int, Field(gt=0)]
    offer_ends: date | None


class ValueRange(_Strict):
    low: NonNegative
    high: NonNegative

    @model_validator(mode="after")
    def _check_order(self) -> "ValueRange":
        if self.low > self.high:
            raise ValueError("value_if_used must satisfy low <= high")
        return self


class Perk(_Strict):
    id: str
    name: str
    description: str
    value_if_used: ValueRange
    requires_user_confirmation: bool


class Fees(_Strict):
    fx_fee_percent: Annotated[Decimal, Field(ge=0, le=5)]
    purchase_apr: Annotated[Decimal, Field(ge=0, le=40)]
    cash_advance_apr: Annotated[Decimal, Field(ge=0, le=40)]


class CardRecord(_Strict):
    id: Annotated[str, Field(pattern=r"^[a-z0-9]+(_[a-z0-9]+)*$")]
    name: str
    issuer: str
    network: Literal["visa", "mastercard", "amex"]
    reward_type: Literal["cash_back", "points"]
    last_verified: date
    sources: Annotated[list[Source], Field(min_length=1)]
    annual_fee: AnnualFee
    earn_rules: Annotated[list[EarnRule], Field(min_length=1)]
    points_program: PointsProgram | None = None
    signup_bonus: SignupBonus | None
    perks: list[Perk]
    fees: Fees
    notes: str = ""

    @model_validator(mode="after")
    def _check_card(self) -> "CardRecord":
        # Rule 3: each category at most once, exactly one everything_else.
        seen: set[str] = set()
        for rule in self.earn_rules:
            if rule.category in seen:
                raise ValueError(f"category {rule.category!r} appears more than once")
            seen.add(rule.category)
        if "everything_else" not in seen:
            raise ValueError("earn_rules must include an everything_else rule")

        # Rule 4: rate unit matches reward type.
        expected_unit = "points_per_dollar" if self.reward_type == "points" else "percent"
        for rule in self.earn_rules:
            if rule.rate_unit != expected_unit:
                raise ValueError(
                    f"rate_unit {rule.rate_unit!r} on {rule.category!r} does not match "
                    f"reward_type {self.reward_type!r} (expected {expected_unit!r})"
                )

        # Rule 7: perk ids unique.
        perk_ids = [perk.id for perk in self.perks]
        if len(perk_ids) != len(set(perk_ids)):
            raise ValueError("each perk id must be unique")

        # Rule 8: points program and bonus unit match reward type.
        if self.reward_type == "points" and self.points_program is None:
            raise ValueError("points_program is required for a points card")
        if self.reward_type == "cash_back" and self.points_program is not None:
            raise ValueError("points_program is only allowed on a points card")
        if (
            self.reward_type == "cash_back"
            and self.signup_bonus is not None
            and self.signup_bonus.unit == "points"
        ):
            raise ValueError("signup_bonus in points is only allowed on a points card")

        # Rule 10 (part 1): verified on or after every source was retrieved.
        for source in self.sources:
            if source.retrieved > self.last_verified:
                raise ValueError(
                    f"source retrieved {source.retrieved} is after last_verified "
                    f"{self.last_verified}"
                )
        return self
