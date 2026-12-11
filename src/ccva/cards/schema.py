"""Pydantic models for a card record. The rules are documented in docs/DATA.md.

Every model forbids unknown fields (rule 1), so a typo in a field name is an error,
not silently ignored data. Numbers are Decimal so money is exact.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RateUnit = Literal["points_per_dollar", "percent"]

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
# Intro offers can be much richer for a short time, so they get twice the normal limit.
MAX_INTRO_RATE = {unit: limit * 2 for unit, limit in MAX_RATE.items()}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(_Strict):
    url: Annotated[str, Field(pattern=r"^https://", description="must use https (rule 9)")]
    retrieved: date


MAX_FEE_PER_YEAR = Decimal(2000)
PERIODS_PER_YEAR = {"annual": 1, "monthly": 12}


class FeeWaiver(_Strict):
    """A condition that removes some or all of the fee, for example a minimum balance."""

    id: str
    condition: str
    waived_amount: Annotated[Decimal, Field(gt=0)]


class CardFee(_Strict):
    """The card's fee. Every amount is charged once per `period`."""

    amount: Annotated[Decimal, Field(ge=0, le=MAX_FEE_PER_YEAR)]
    period: Literal["annual", "monthly"]
    additional_card: Annotated[Decimal, Field(ge=0, le=MAX_FEE_PER_YEAR)]
    first_year_waived: bool
    waivers: list[FeeWaiver]

    @model_validator(mode="after")
    def _check_fee(self) -> "CardFee":
        per_year = PERIODS_PER_YEAR[self.period]
        for name, value in (("amount", self.amount), ("additional_card", self.additional_card)):
            if value * per_year > MAX_FEE_PER_YEAR:
                raise ValueError(f"{name} {value} {self.period} is above {MAX_FEE_PER_YEAR} a year")
        ids = [waiver.id for waiver in self.waivers]
        if len(ids) != len(set(ids)):
            raise ValueError("each fee waiver id must be unique")
        for waiver in self.waivers:
            if waiver.waived_amount > self.amount:
                raise ValueError(
                    f"waived_amount {waiver.waived_amount} on waiver {waiver.id!r} is more "
                    f"than the fee {self.amount}"
                )
        return self


class Cap(_Strict):
    amount: Annotated[Decimal, Field(gt=0)]
    period: Literal["monthly", "annual"]


def _check_rate_limit(
    name: str, value: Decimal | None, unit: RateUnit, limits: dict[str, Decimal] = MAX_RATE
) -> None:
    limit = limits[unit]
    if value is not None and value > limit:
        raise ValueError(f"{name} {value} is above the {limit} limit for {unit}")


def _check_unique(name: str, categories: list[str]) -> None:
    if len(categories) != len(set(categories)):
        raise ValueError(f"{name} lists a category more than once")


class _RateWithCap(_Strict):
    """A rate, with an optional spending cap and the rate that applies after it."""

    rate: NonNegative
    rate_unit: RateUnit
    cap: Cap | None
    rate_after_cap: NonNegative | None

    @model_validator(mode="after")
    def _check_rates(self):
        _check_rate_limit("rate", self.rate, self.rate_unit)
        _check_rate_limit("rate_after_cap", self.rate_after_cap, self.rate_unit)
        if self.cap is not None and self.rate_after_cap is None:
            raise ValueError("rate_after_cap is required when a cap is set")
        return self


class EarnRule(_RateWithCap):
    category: Category


class SharedCap(_Strict):
    """One spending cap shared by several categories (rule 14)."""

    categories: Annotated[list[Category], Field(min_length=2)]
    amount: Annotated[Decimal, Field(gt=0)]
    period: Literal["monthly", "annual"]
    rate_after_cap: NonNegative

    @model_validator(mode="after")
    def _check_categories(self) -> "SharedCap":
        _check_unique("categories", self.categories)
        return self


class CategoryChoice(_RateWithCap):
    """The cardholder picks `choose` categories from `options` to earn `rate` (rule 15)."""

    choose: Annotated[int, Field(gt=0)]
    options: Annotated[list[Category], Field(min_length=1)]

    @model_validator(mode="after")
    def _check_choice(self) -> "CategoryChoice":
        _check_unique("options", self.options)
        if "everything_else" in self.options:
            raise ValueError("everything_else cannot be a chosen category option")
        if self.choose > len(self.options):
            raise ValueError(f"choose {self.choose} is more than the {len(self.options)} options")
        return self


class Duration(_Strict):
    value: Annotated[int, Field(gt=0)]
    unit: Literal["weeks", "months"]


class IntroRate(_Strict):
    """A higher rate for a limited time after the account opens (rule 13)."""

    categories: Literal["all"] | Annotated[list[Category], Field(min_length=1)]
    rate: NonNegative
    rate_unit: RateUnit
    # "replaces": `rate` is the whole rate. "adds": `rate` is paid on top of the normal rate.
    stacking: Literal["replaces", "adds"]
    duration: Duration
    spend_cap: Annotated[Decimal, Field(gt=0)] | None
    offer_ends: date | None

    @model_validator(mode="after")
    def _check_intro(self) -> "IntroRate":
        _check_rate_limit("rate", self.rate, self.rate_unit, MAX_INTRO_RATE)
        if self.categories != "all":
            _check_unique("categories", self.categories)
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
    """One part of a welcome offer (rule 12). A card may have several parts."""

    amount: Annotated[Decimal, Field(gt=0)]
    unit: Literal["points", "dollars"]
    min_spend: NonNegative
    window_months: Annotated[int, Field(gt=0)]
    frequency: Literal["once", "each_month"]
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
    card_fee: CardFee
    earn_rules: Annotated[list[EarnRule], Field(min_length=1)]
    shared_caps: list[SharedCap]
    chosen_categories: list[CategoryChoice]
    intro_rates: list[IntroRate]
    points_program: PointsProgram | None = None
    signup_bonuses: list[SignupBonus]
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
        # Rules 13 and 15 apply the same check to intro rates and chosen categories.
        expected_unit = "points_per_dollar" if self.reward_type == "points" else "percent"
        rated = [(f"earn rule {r.category!r}", r) for r in self.earn_rules]
        rated += [("intro rate", r) for r in self.intro_rates]
        rated += [("chosen categories", r) for r in self.chosen_categories]
        for label, item in rated:
            if item.rate_unit != expected_unit:
                raise ValueError(
                    f"rate_unit {item.rate_unit!r} on {label} does not match "
                    f"reward_type {self.reward_type!r} (expected {expected_unit!r})"
                )

        # Rule 14: shared caps refer to uncapped earn rules, each in one shared cap at most.
        rules = {rule.category: rule for rule in self.earn_rules}
        in_shared_cap: set[str] = set()
        for shared in self.shared_caps:
            _check_rate_limit("rate_after_cap", shared.rate_after_cap, expected_unit)
            for category in shared.categories:
                if category not in rules:
                    raise ValueError(f"shared cap category {category!r} has no earn rule")
                if rules[category].cap is not None:
                    raise ValueError(
                        f"category {category!r} has its own cap and cannot share a cap"
                    )
                if category in in_shared_cap:
                    raise ValueError(f"category {category!r} is in more than one shared cap")
                in_shared_cap.add(category)

        # Rule 15: a chosen-category option must not also have a fixed earn rule.
        for choice in self.chosen_categories:
            for category in choice.options:
                if category in rules:
                    raise ValueError(
                        f"chosen category option {category!r} also has a fixed earn rule"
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
        if self.reward_type == "cash_back" and any(
            bonus.unit == "points" for bonus in self.signup_bonuses
        ):
            raise ValueError("signup_bonuses in points are only allowed on a points card")

        # Rule 10 (part 1): verified on or after every source was retrieved.
        for source in self.sources:
            if source.retrieved > self.last_verified:
                raise ValueError(
                    f"source retrieved {source.retrieved} is after last_verified "
                    f"{self.last_verified}"
                )
        return self
