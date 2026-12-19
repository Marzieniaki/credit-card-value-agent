"""Worst case, best case and each unknown driver's swing (design: approach A).

Each unknown driver is tried at its low and high end with the others at typical. That tells
which end is bad and which is good; worst = every unknown at its bad end, best = at its good
end. Tests check this against every combination of ends on all real cards.
"""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from ccva.calculator import MoneyRange
from ccva.cards.schema import CardRecord
from ccva.questions.answers import Answers, check_answers
from ccva.questions.evaluate import Year, typical_values, value_at
from ccva.value_model import Driver, ValueModel


class Swing(BaseModel):
    """The card's value with one driver at its low and its high end, others at typical."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    driver: Driver
    v_low: Decimal
    v_high: Decimal

    @property
    def size(self) -> Decimal:
        return abs(self.v_high - self.v_low)

    @property
    def crosses(self) -> bool:
        """True if the two values lie on different sides of zero (0 counts as not worth it)."""
        return min(self.v_low, self.v_high) <= 0 < max(self.v_low, self.v_high)


def unknown_drivers(model: ValueModel, answers: Answers) -> list[Driver]:
    """Drivers without a known answer ("don't know" included), in value-model order."""
    return [d for d in model.drivers if d.id not in answers.known]


def _base(model: ValueModel, answers: Answers) -> dict[str, Decimal]:
    """Known answers, else typical values; a yes/no driver answered "not sure" counts as no."""
    base = typical_values(model) | dict(answers.known)
    for d in model.drivers:
        if d.id in answers.dont_know and d.plausible_range.unit == "chance":
            base[d.id] = d.plausible_range.low
    return base


def driver_swings(
    card: CardRecord, model: ValueModel, answers: Answers, today: date, year: Year = "year2_plus"
) -> list[Swing]:
    base = _base(model, answers)
    swings = []
    for d in unknown_drivers(model, answers):
        r = d.plausible_range
        v_low = value_at(card, model, base | {d.id: r.low}, today, year)
        v_high = value_at(card, model, base | {d.id: r.high}, today, year)
        swings.append(Swing(driver=d, v_low=v_low, v_high=v_high))
    return swings


def _ends(model: ValueModel, answers: Answers, swings: list[Swing]):
    base = _base(model, answers)
    worst, best = dict(base), dict(base)
    for s in swings:
        r = s.driver.plausible_range
        low_is_bad = s.v_low <= s.v_high
        worst[s.driver.id] = r.low if low_is_bad else r.high
        best[s.driver.id] = r.high if low_is_bad else r.low
    return base, worst, best


def range_from_swings(
    card: CardRecord,
    model: ValueModel,
    answers: Answers,
    swings: list[Swing],
    today: date,
    year: Year = "year2_plus",
) -> MoneyRange:
    """Bad ends at the calculator's `low` level, typical at `mid`, good ends at `high`.

    The levels only change perk values, so "worth it" holds only if the card is still worth
    it with every perk at its lowest value (review finding #1: verdict and range agree)."""
    base, worst, best = _ends(model, answers, swings)
    return MoneyRange(
        low=value_at(card, model, worst, today, year, "low"),
        mid=value_at(card, model, base, today, year, "mid"),
        high=value_at(card, model, best, today, year, "high"),
    )


def net_value_range(
    card: CardRecord, model: ValueModel, answers: Answers, today: date
) -> MoneyRange:
    """Year 2+ net value: low = worst case, mid = unknowns at typical, high = best case."""
    return result_range(card, model, answers, today, "year2_plus")


def result_range(
    card: CardRecord, model: ValueModel, answers: Answers, today: date, year: Year
) -> MoneyRange:
    """The agent's headline range for one year (the same figures the verdict uses for year 2+);
    bad and good ends are found from that year's swings."""
    check_answers(model, answers)
    swings = driver_swings(card, model, answers, today, year)
    return range_from_swings(card, model, answers, swings, today, year)
