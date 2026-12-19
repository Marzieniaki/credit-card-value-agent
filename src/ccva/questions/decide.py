"""Decide the next question, or stop with a verdict (PLAN.md Phase 4, steps 1-5)."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ccva.calculator import MoneyRange
from ccva.cards.schema import CardRecord
from ccva.questions.answers import Answers, check_answers
from ccva.questions.value_range import Swing, driver_swings, range_from_swings
from ccva.value_model import Driver, ValueModel

Status = Literal["ask", "worth_it", "not_worth_it", "depends"]


class Decision(BaseModel):
    """What to do next. `driver` is set only when status is "ask"."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Status
    driver: Driver | None
    value_range: MoneyRange


def choose_driver(swings1: list[Swing], swings2: list[Swing], askable: set[str]) -> Driver | None:
    """The next driver to ask, from its year-1 and year-2+ swings (same drivers, same order).

    A driver's size is the larger of its two swings; crossing zero is judged on year 2+, as the
    verdict is. Pick the crossing driver with the largest size, else the largest size above 0,
    else the first askable driver in value-model order (its answer moves no dollar figure, but
    it is still asked, so nothing about the person is made up). Ties go to the earliest."""
    pairs = [(s1, s2) for s1, s2 in zip(swings1, swings2, strict=True) if s2.driver.id in askable]
    if not pairs:
        return None

    def size(pair: tuple[Swing, Swing]) -> Decimal:
        return max(pair[0].size, pair[1].size)

    pool = [p for p in pairs if p[1].crosses] or [p for p in pairs if size(p) > 0]
    if not pool:
        return pairs[0][1].driver
    best = pool[0]
    for pair in pool[1:]:
        if size(pair) > size(best):
            best = pair
    return best[1].driver


def decide(
    card: CardRecord, model: ValueModel, answers: Answers, asked: int, today: date
) -> Decision:
    """Ask the next askable driver, or, when none is left, stop with the verdict.

    Every driver is asked: there is no minimum or maximum count and no early stop. `asked` is
    kept for callers and no longer changes the decision."""
    check_answers(model, answers)
    swings2 = driver_swings(card, model, answers, today, "year2_plus")
    value_range = range_from_swings(card, model, answers, swings2, today)
    askable = {s.driver.id for s in swings2} - answers.dont_know
    if askable:
        swings1 = driver_swings(card, model, answers, today, "year1")
        driver = choose_driver(swings1, swings2, askable)
        return Decision(status="ask", driver=driver, value_range=value_range)
    status: Status = "depends"
    if value_range.low > 0:
        status = "worth_it"
    elif value_range.high <= 0:
        status = "not_worth_it"
    return Decision(status=status, driver=None, value_range=value_range)


def next_question(
    card: CardRecord, model: ValueModel, answers: Answers, asked: int, today: date
) -> Driver | None:
    return decide(card, model, answers, asked, today).driver
