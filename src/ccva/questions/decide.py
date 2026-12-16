"""Decide the next question, or stop with a verdict (PLAN.md Phase 4, steps 1-5)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ccva.calculator import MoneyRange
from ccva.cards.schema import CardRecord
from ccva.questions.answers import Answers, check_answers
from ccva.questions.value_range import Swing, driver_swings, range_from_swings
from ccva.value_model import Driver, ValueModel

MAX_QUESTIONS = 8

Status = Literal["ask", "worth_it", "not_worth_it", "depends"]


class Decision(BaseModel):
    """What to do next. `driver` is set only when status is "ask"."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Status
    driver: Driver | None
    value_range: MoneyRange


def choose_driver(swings: list[Swing], askable: set[str]) -> Driver | None:
    """The crossing swing with the largest size, else the largest swing; ties go to the
    earliest in `swings`. Only drivers whose id is in `askable` are considered, and never one
    whose swing is 0: its answer cannot change the value, so asking it would waste a question."""
    candidates = [s for s in swings if s.driver.id in askable and s.size > 0]
    if not candidates:
        return None
    crossing = [s for s in candidates if s.crosses]
    pool = crossing or candidates
    best = pool[0]
    for s in pool[1:]:
        if s.size > best.size:
            best = s
    return best.driver


def decide(
    card: CardRecord, model: ValueModel, answers: Answers, asked: int, today: date
) -> Decision:
    check_answers(model, answers)
    swings = driver_swings(card, model, answers, today)
    value_range = range_from_swings(card, model, answers, swings, today)

    def stop(status: Status) -> Decision:
        return Decision(status=status, driver=None, value_range=value_range)

    if value_range.low > 0:
        return stop("worth_it")
    if value_range.high <= 0:
        return stop("not_worth_it")
    if asked >= MAX_QUESTIONS:
        return stop("depends")
    askable = {s.driver.id for s in swings} - answers.dont_know
    driver = choose_driver(swings, askable)
    if driver is None:
        return stop("depends")
    return Decision(status="ask", driver=driver, value_range=value_range)


def next_question(
    card: CardRecord, model: ValueModel, answers: Answers, asked: int, today: date
) -> Driver | None:
    return decide(card, model, answers, asked, today).driver
