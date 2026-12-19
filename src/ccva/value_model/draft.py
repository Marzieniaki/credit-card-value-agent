"""Ask Claude to word the questions for a card's drivers, then merge and validate.

Code decides which drivers exist (build.py). Claude only writes each question, and for yes/no
drivers (perk use, fee waivers) guesses how likely a typical cardholder is to say yes.
The client is passed in, so tests use a fake one and never touch the network.
"""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from ccva.cards.schema import CardRecord
from ccva.value_model.build import build_drivers
from ccva.value_model.models import Driver, ValueModel, ValueModelError
from ccva.value_model.ranges import folded_categories, spend_driver_categories
from ccva.value_model.validate import MAX_QUESTION, validate_value_model

MODEL = "claude-opus-5-5"
MAX_TOKENS = 8000
YES_NO_KINDS = ("perk_use", "fee_waiver", "welcome_offer")


class DriverWording(BaseModel):
    """Claude's answer for one driver. A float, because structured output takes plain numbers."""

    model_config = ConfigDict(extra="forbid")

    driver_id: str
    question: str
    typical_chance: float | None


class DraftWording(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drivers: list[DriverWording]


PROMPT = """You are writing the questions a Canadian credit card advisor will ask one person, \
to work out whether the card below is worth it for them.

The card record (JSON):
{card_json}

The drivers: the unknowns about the person that change what this card is worth. Write one \
question for each, and return exactly these driver ids, each once:
{driver_lines}

About spend:everything_else: {everything_else}

Rules for each question:
- One plain question in the second person ("you"), at most {max_question} characters, ending \
with "?", on a single line.
- For spending, ask for an average month in Canadian dollars.{foreign_rule}
- For a perk, ask whether the person would actually use it, naming it as the card does.
- For a fee waiver, ask whether the person meets the condition, as the card states it.
- For the carried balance, ask about the balance they usually leave unpaid after the due date.
- For redemption style, ask how they would redeem points (for example travel booked through \
the program versus statement credits), in words a beginner understands.
- For additional cards, ask how many extra cards they would add for other people.
- Use the card's own wording where it helps (for example what counts as a category for this \
issuer). Do not invent numbers, terms or conditions that are not in the card record.

typical_chance: for perk_use, fee_waiver and welcome_offer drivers only, a number from 0 to 1: \
how likely a typical holder of this card is to say yes. For every other driver, null.
"""


# The calculator adds foreign-currency spend on top of every other category, so each
# purchase must be counted in exactly one question.
FOREIGN_RULE = (
    "\n- Every spending question except spend:foreign_currency asks about purchases in "
    "Canadian dollars, not counting purchases charged in a foreign currency, and says so. "
    "The spend:foreign_currency question asks about purchases charged in a foreign currency, "
    "not counted in any other question, and says so."
)


def _everything_else_text(card: CardRecord, drivers: list[Driver]) -> str:
    except_ = [c for c in sorted(spend_driver_categories(card)) if c != "everything_else"]
    if any(d.kind == "foreign_spend" for d in drivers) and "foreign_currency" not in except_:
        except_.append("foreign_currency")
    included = folded_categories(card)
    return (
        f"This covers all spending except: {', '.join(except_) or 'nothing'}; "
        f"it includes {', '.join(included) or 'only spending that fits no category'} "
        "and anything else not asked about separately."
    )


def build_prompt(card: CardRecord, drivers: list[Driver]) -> str:
    """The single user message sent to Claude for this card."""
    lines = []
    for d in drivers:
        r = d.plausible_range
        lines.append(
            f"- {d.id} (kind {d.kind}, ref {d.ref}): plausible range {r.low} / {r.typical} / "
            f"{r.high} {r.unit}"
        )
    return PROMPT.format(
        card_json=card.model_dump_json(indent=2),
        driver_lines="\n".join(lines),
        everything_else=_everything_else_text(card, drivers),
        max_question=MAX_QUESTION,
        foreign_rule=FOREIGN_RULE if any(d.kind == "foreign_spend" for d in drivers) else "",
    )


def draft_value_model(card: CardRecord, client) -> ValueModel:
    """One Claude call for `card`; returns a validated model or raises ValueModelError."""
    drivers = build_drivers(card)
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        output_format=DraftWording,
        messages=[{"role": "user", "content": build_prompt(card, drivers)}],
    )
    if response.stop_reason == "refusal":
        raise ValueModelError(f"{card.id}: Claude refused the request")
    answer = response.parsed_output
    if answer is None:
        raise ValueModelError(f"{card.id}: Claude returned no usable answer")
    return validate_value_model(_merge(card, drivers, answer), card)


def _merge(card: CardRecord, drivers: list[Driver], answer: DraftWording) -> ValueModel:
    def fail(message: str) -> None:
        raise ValueModelError(f"{card.id}: Claude's answer: {message}")

    wording: dict[str, DriverWording] = {}
    for item in answer.drivers:
        if item.driver_id in wording:
            fail(f"driver {item.driver_id} appears twice")
        wording[item.driver_id] = item
    known = {d.id for d in drivers}
    unknown = sorted(set(wording) - known)
    missing = sorted(known - set(wording))
    if unknown or missing:
        fail(f"unknown drivers {unknown}, missing drivers {missing}")

    merged = []
    for d in drivers:
        item = wording[d.id]
        update: dict = {"question": item.question}
        if d.kind in YES_NO_KINDS:
            chance = item.typical_chance
            if chance is None or not 0 <= chance <= 1:
                fail(f"driver {d.id} needs typical_chance from 0 to 1, got {chance}")
            typical = Decimal(str(round(chance, 2)))
            update["plausible_range"] = d.plausible_range.model_copy(update={"typical": typical})
        elif item.typical_chance is not None:
            fail(f"driver {d.id} is not a yes/no driver, so typical_chance must be null")
        merged.append(d.model_copy(update=update))
    return ValueModel(card_id=card.id, card_last_verified=card.last_verified, drivers=merged)
