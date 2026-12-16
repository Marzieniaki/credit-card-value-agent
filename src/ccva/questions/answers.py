"""A person's answers so far, and the checks that keep them usable by the calculator."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from ccva.value_model import Driver, ValueModel
from ccva.value_model.validate import BOUNDS


class AnswerError(ValueError):
    """An answer does not fit its driver. The message names the driver."""


class Answers(BaseModel):
    """Known answers by driver id, in the driver's unit, and the drivers answered "don't know".

    Yes/no drivers: 1 for yes, 0 for no. redemption_style: the cents value of the chosen level.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    known: dict[str, Decimal] = {}
    dont_know: frozenset[str] = frozenset()


def _check_value(driver: Driver, value: Decimal) -> None:
    r = driver.plausible_range
    if r.unit in BOUNDS:
        lowest, highest = BOUNDS[r.unit]
        if not lowest <= value <= highest:
            raise AnswerError(f"{driver.id}: {value} is outside {lowest:,} to {highest:,}")
        if r.unit == "cards" and value != value.to_integral_value():
            raise AnswerError(f"{driver.id}: the number of extra cards must be a whole number")
    elif r.unit == "chance":
        if value not in (0, 1):
            raise AnswerError(f"{driver.id}: a yes/no answer must be 1 (yes) or 0 (no)")
    elif r.unit == "cents_per_point":
        if value not in (r.low, r.typical, r.high):
            raise AnswerError(
                f"{driver.id}: must be one of the card's point values {r.low}, {r.typical}, "
                f"{r.high}"
            )


def check_answers(model: ValueModel, answers: Answers) -> Answers:
    """Return `answers` unchanged if every answer fits its driver; else raise AnswerError."""
    drivers = {d.id: d for d in model.drivers}
    for driver_id in sorted(set(answers.known) | answers.dont_know):
        if driver_id not in drivers:
            raise AnswerError(f"{driver_id}: no such question for {model.card_id}")
    for driver_id in sorted(set(answers.known) & answers.dont_know):
        raise AnswerError(f"{driver_id}: answered and also marked don't know")
    for driver_id, value in answers.known.items():
        _check_value(drivers[driver_id], value)
    return answers
