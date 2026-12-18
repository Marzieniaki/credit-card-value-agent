"""Decide the next question, or stop with a verdict (PLAN.md Phase 4, steps 1-5)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ccva.calculator import MoneyRange
from ccva.cards.schema import CardRecord
from ccva.questions.answers import Answers, check_answers
from ccva.questions.value_range import Swing, driver_swings, range_from_swings
from ccva.value_model import Driver, ValueModel

MIN_QUESTIONS = 5  # ask at least this many, so the result feels personal
MAX_QUESTIONS = 10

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

    certain: Status | None = None
    if value_range.low > 0:
        certain = "worth_it"
    elif value_range.high <= 0:
        certain = "not_worth_it"
    if certain is not None and asked >= MIN_QUESTIONS:
        return stop(certain)
    if asked >= MAX_QUESTIONS:
        return stop(certain or "depends")
    askable = {s.driver.id for s in swings} - answers.dont_know
    driver = choose_driver(swings, askable)
    if driver is None and asked < MIN_QUESTIONS:
        driver = first_unanswered(model, answers)
    if driver is None:
        return stop(certain or "depends")
    return Decision(status="ask", driver=driver, value_range=value_range)


def first_unanswered(model: ValueModel, answers: Answers) -> Driver | None:
    """The first driver, in the value model's order, with no answer and no "don't know".

    Used only to reach MIN_QUESTIONS: its answer may not change the value, but it makes the
    interview feel personal (design: 2026-12-18-piggy-bank-design.md)."""
    for d in model.drivers:
        if d.id not in answers.known and d.id not in answers.dont_know:
            return d
    return None


def next_question(
    card: CardRecord, model: ValueModel, answers: Answers, asked: int, today: date
) -> Driver | None:
    return decide(card, model, answers, asked, today).driver
