"""The four tools Claude can call: schemas, input checks and dispatch.

Every input is validated by a Pydantic model before anything runs. A bad input or a broken
rule becomes an error result for Claude ({"error": ...}, is_error true); nothing raises.
"""

from difflib import SequenceMatcher
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    StringConstraints,
    ValidationError,
)

from ccva.agent.result import build_result
from ccva.agent.session import AgentError, Session, card_summary
from ccva.questions import AnswerError

MAX_MATCHES = 5
CLOSE_ENOUGH = 0.6


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LookupInput(_Input):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ModelInput(_Input):
    card_id: str


class AnswerInput(_Input):
    driver_id: str
    value: StrictBool | StrictInt | StrictFloat | StrictStr


class CalculateInput(_Input):
    pass


def lookup_card(session: Session, query: str) -> dict:
    q = query.lower()
    cards = list(session.cards.values())
    if q in session.cards:
        return {"found": card_summary(session.cards[q], session.today)}
    containing = [c for c in cards if q in c.name.lower() or q in c.id]
    if len(containing) == 1:
        return {"found": card_summary(containing[0], session.today)}
    if not containing:

        def closeness(name: str) -> float:
            words = [name.lower(), *name.lower().split()]
            return max(SequenceMatcher(None, q, w).ratio() for w in words)

        scored = sorted(((closeness(c.name), i) for i, c in enumerate(cards)), reverse=True)
        containing = [cards[i] for score, i in scored if score >= CLOSE_ENOUGH]
    return {"matches": [{"id": c.id, "name": c.name} for c in containing[:MAX_MATCHES]]}


TOOL_SPECS = [
    (
        "lookup_card",
        LookupInput,
        "Find a card by its id or part of its name. Returns the card (id, name, fee, "
        "last-verified date, freshness, sources) when one card matches, else a list of "
        "close matches to offer the person, which may be empty.",
        lambda s, i: lookup_card(s, i.query),
    ),
    (
        "get_value_model",
        ModelInput,
        "Open the card for this conversation (only one card per conversation). Returns its "
        "questions and the first question to ask, or a stop if no question is needed.",
        lambda s, i: s.open_card(i.card_id),
    ),
    (
        "record_answer",
        AnswerInput,
        "Record the person's answer to the current question only. value: a number for "
        'dollars, true/false for yes/no, "low"/"mid"/"high" for how points are '
        'redeemed, a whole number 0-10 for extra cards, or "unknown" if they do not know. '
        'During a follow-up, value is "under", "between", "over", a number, or "unknown". '
        "Returns the next question, a follow-up, or a stop with the verdict.",
        lambda s, i: s.record_answer(i.driver_id, i.value),
    ),
    (
        "calculate",
        CalculateInput,
        "After a stop: the full result (verdict, year 1 and year 2+ ranges, breakdown, "
        "break-even, assumptions, warnings, last-verified date). Every figure to tell the "
        "person comes from here.",
        lambda s, i: build_result(s),
    ),
]

TOOLS = [
    {
        "name": name,
        "description": description,
        "input_schema": model.model_json_schema(),
        "eager_input_streaming": True,
    }
    for name, model, description, _ in TOOL_SPECS
]
_DISPATCH = {name: (model, run) for name, model, _, run in TOOL_SPECS}


def _problems(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(x) for x in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors()
    )


def run_tool(session: Session, name: str, raw_input) -> tuple[dict, bool]:
    """Run one tool call. Returns (result, is_error)."""
    if name not in _DISPATCH:
        return {"error": f"There is no tool called {name!r}. Tools: {', '.join(_DISPATCH)}."}, True
    model, run = _DISPATCH[name]
    try:
        tool_input = model.model_validate(raw_input)
    except ValidationError as exc:
        return {"error": f"Invalid input for {name}: {_problems(exc)}"}, True
    try:
        return run(session, tool_input), False
    except (AgentError, AnswerError) as exc:
        return {"error": str(exc)}, True
    except Exception as exc:  # a bug must not leave a tool call without its result
        return {"error": f"The tool failed unexpectedly ({type(exc).__name__})."}, True
