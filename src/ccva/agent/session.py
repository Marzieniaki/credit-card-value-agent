"""One conversation's state, owned by code, and the rules of the strict interview."""

import math
from datetime import date
from decimal import Decimal

from ccva.agent.brackets import CHOICES, Bracket, brackets
from ccva.calculator.models import round_cents
from ccva.cards import CardRecord, freshness
from ccva.questions import AnswerError, Answers, Decision, check_answers, decide
from ccva.value_model import Driver, ValueModel

UNKNOWN = "unknown"
BALANCE = "carried_balance"
LEVELS = {"low": "low", "mid": "typical", "high": "high"}
DOLLAR_UNITS = ("dollars_per_month", "dollars")
FOLLOW_UP_FORM = 'one of "under", "between", "over"; a number of dollars; or "unknown"'


class AgentError(ValueError):
    """A broken rule or a bad value. The message is shown to Claude as a tool error."""


def money(value: Decimal) -> str:
    return f"{round_cents(value):.2f}"


def _number(value) -> Decimal | None:
    """A finite JSON number (never a bool or a string), as a Decimal; else None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return Decimal(str(value))


def card_summary(card: CardRecord, today: date) -> dict:
    return {
        "id": card.id,
        "name": card.name,
        "issuer": card.issuer,
        "fee": f"{money(card.card_fee.amount)} {card.card_fee.period}",
        "last_verified": card.last_verified.isoformat(),
        "freshness": freshness(card, today),
        "sources": [s.url for s in card.sources],
    }


class Session:
    def __init__(
        self,
        today: date,
        cards: dict[str, CardRecord],
        models: dict[str, ValueModel],
        card_id: str | None = None,
    ):
        self.today = today
        self.cards = cards
        self.models = models
        self.card_id: str | None = None
        self.answers = Answers()
        self.asked = 0
        self.pending: str | None = None
        self.follow_up: str | None = None  # driver id of an open "not sure" follow-up
        self.rough: dict[str, Bracket] = {}  # the bracket each driver was answered with
        self.follow_ups: list[str] = []  # every driver a follow-up was opened for, in order
        self.decision: Decision | None = None
        self.conditional = False
        self.finished = False
        self.messages: list = []
        self.tokens = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
        }
        if card_id is not None:
            self.open_card(card_id)

    # --- helpers -------------------------------------------------------------------------

    @property
    def card(self) -> CardRecord:
        if self.card_id is None:
            raise AgentError("No card is open yet. Call get_value_model with the card's id first.")
        return self.cards[self.card_id]

    @property
    def model(self) -> ValueModel:
        return self.models[self.card.id]

    def driver(self, driver_id: str) -> Driver:
        for d in self.model.drivers:
            if d.id == driver_id:
                return d
        raise AgentError(f"{driver_id}: no such question for {self.card.id}.")

    def card_summary(self) -> dict:
        return card_summary(self.card, self.today)

    def answer_form(self, d: Driver) -> str:
        r = d.plausible_range
        forms = {
            "dollars_per_month": "a number of dollars per month",
            "dollars": "a number of dollars",
            "chance": "true (yes) or false (no)",
            "cards": "a whole number from 0 to 10",
        }
        if r.unit == "cents_per_point":
            basis = self.card.points_program.valuation_basis if self.card.points_program else ""
            form = (
                f'one of "low", "mid", "high" (low = {r.low} cents a point, mid = {r.typical}, '
                f"high = {r.high}). {basis}"
            )
        else:
            form = forms[r.unit]
        return f'{form}; or "unknown" if they do not know'

    def question(self, driver_id: str) -> dict:
        d = self.driver(driver_id)
        return {"driver_id": d.id, "question": d.question, "answer_form": self.answer_form(d)}

    def follow_up_payload(self, d: Driver) -> dict:
        return {
            "follow_up": {
                "driver_id": d.id,
                "question": d.question,
                "brackets": [
                    {"choice": b.choice, "label": b.label, "uses": str(b.uses)}
                    for b in brackets(d.plausible_range)
                ],
                "answer_form": FOLLOW_UP_FORM,
            }
        }

    def to_answer(self, d: Driver, value) -> Decimal | None:
        """The answer in the driver's unit, or None for "unknown". Raises AgentError."""
        if value == UNKNOWN and isinstance(value, str):
            return None
        r = d.plausible_range
        bad = AgentError(f"{d.id} expects {self.answer_form(d)}. Got {value!r}.")
        if r.unit in ("dollars_per_month", "dollars"):
            number = _number(value)
            if number is None or number < 0:
                raise bad
            return number
        if r.unit == "chance":
            if not isinstance(value, bool):
                raise bad
            return Decimal(int(value))
        if r.unit == "cents_per_point":
            if not isinstance(value, str) or value not in LEVELS:
                raise bad
            return getattr(r, LEVELS[value])
        if r.unit == "cards":
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10:
                raise bad
            return Decimal(value)
        raise bad  # pragma: no cover - every unit is handled above

    def _stop(self) -> dict:
        assert self.decision is not None
        self.finished = True
        self.pending = None
        verdict = "worth_it_if_paid_in_full" if self.conditional else self.decision.status
        r = self.decision.value_range
        return {
            "stop": {
                "verdict": verdict,
                "value_range": {"low": money(r.low), "mid": money(r.mid), "high": money(r.high)},
                "questions_asked": self.asked,
            }
        }

    def _advance(self) -> dict:
        self.decision = decide(self.card, self.model, self.answers, self.asked, self.today)
        if self.decision.status in ("ask", "depends") and BALANCE in self.answers.dont_know:
            paid = Answers(
                known=dict(self.answers.known) | {BALANCE: Decimal(0)},
                dont_know=self.answers.dont_know - {BALANCE},
            )
            in_full = decide(self.card, self.model, paid, self.asked, self.today)
            if in_full.status == "worth_it":
                self.conditional = True
                self.decision = in_full
        if self.decision.status != "ask":
            return self._stop()
        assert self.decision.driver is not None
        self.pending = self.decision.driver.id
        return {"next": self.question(self.pending)}

    # --- the rules -----------------------------------------------------------------------

    def open_card(self, card_id: str) -> dict:
        if self.card_id is not None and card_id != self.card_id:
            raise AgentError(
                f"This conversation is about {self.card_id}; it can cover only one card."
            )
        if card_id not in self.cards or card_id not in self.models:
            raise AgentError(f"No card with id {card_id!r}. Use lookup_card to find the id.")
        card = self.cards[card_id]
        if freshness(card, self.today) == "stale":
            raise AgentError(
                f"{card.name}: its terms were last checked on {card.last_verified.isoformat()}, "
                "more than 180 days ago, so no verdict can be given."
            )
        if self.card_id is None:
            self.card_id = card_id
            step = self._advance()
        elif self.finished:
            step = self._stop()
        elif self.follow_up:
            step = self.follow_up_payload(self.driver(self.follow_up))
        else:
            step = {"next": self.question(self.pending)} if self.pending else self._advance()
        drivers = [
            {
                "id": d.id,
                "question": d.question,
                "unit": d.plausible_range.unit,
                "plausible_range": {
                    end: str(getattr(d.plausible_range, end)) for end in ("low", "typical", "high")
                },
            }
            for d in self.model.drivers
        ]
        return {"card": self.card_summary(), "drivers": drivers} | step

    def record_answer(self, driver_id: str, value) -> dict:
        self.card  # noqa: B018 - raises AgentError if no card is open
        if self.finished:
            raise AgentError(
                "The interview is finished; answers can no longer change. "
                "The person can type restart to start over."
            )
        if driver_id != self.pending:
            if self.follow_up:
                raise AgentError(
                    f"That question was not asked. The current question is {self.pending}, "
                    'and its "not sure" follow-up is open: offer its ranges again. '
                    f"{self.pending} expects {FOLLOW_UP_FORM}."
                )
            raise AgentError(
                f"That question was not asked. The current question is {self.pending}."
            )
        d = self.driver(driver_id)
        in_follow_up = self.follow_up == driver_id
        bracket = None
        if isinstance(value, str) and value in CHOICES:
            if not in_follow_up:
                raise AgentError(
                    f"{value!r} is a bracket choice: brackets apply only after a follow-up. "
                    f"{d.id} expects {self.answer_form(d)}."
                )
            bracket = next(b for b in brackets(d.plausible_range) if b.choice == value)
            answer = bracket.uses
        else:
            answer = self.to_answer(d, value)
        if answer is None and d.plausible_range.unit in DOLLAR_UNITS and not in_follow_up:
            # The first "not sure" on a dollar question: one rough follow-up, nothing recorded.
            self.follow_up = driver_id
            self.follow_ups.append(driver_id)
            return self.follow_up_payload(d)
        if answer is None:
            answers = Answers(
                known=dict(self.answers.known), dont_know=self.answers.dont_know | {driver_id}
            )
        else:
            answers = Answers(
                known=dict(self.answers.known) | {driver_id: answer},
                dont_know=self.answers.dont_know,
            )
        try:
            check_answers(self.model, answers)
        except AnswerError as exc:
            raise AgentError(f"{exc}. {d.id} expects {self.answer_form(d)}.") from exc
        self.answers = answers
        self.follow_up = None
        if bracket is not None:
            self.rough[driver_id] = bracket
        self.asked += 1
        return self._advance()
