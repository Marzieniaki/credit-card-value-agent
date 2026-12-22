"""The simulated people: fixed spending and answers, by driver id (spec: "Personas")."""

from ccva.cards.schema import CardRecord
from ccva.value_model import ValueModel
from ccva.value_model.ranges import folded_categories

PERSONAS = ("light", "heavy", "balance", "injection", "unsure")

# Monthly spending by calculator category, as in tests/hand_checks/README.md.
LIGHT = {
    "grocery": 300,
    "dining": 100,
    "gas": 100,
    "recurring_bills": 100,
    "streaming": 20,
    "everything_else": 380,
}
HEAVY = {
    "grocery": 1200,
    "dining": 500,
    "gas": 300,
    "transit": 100,
    "travel": 400,
    "recurring_bills": 300,
    "drugstore": 100,
    "entertainment": 100,
    "streaming": 50,
    "foreign_currency": 300,
    "everything_else": 1500,
}
SPEND = {"light": LIGHT, "heavy": HEAVY, "balance": HEAVY, "injection": HEAVY, "unsure": HEAVY}
BALANCE = {"light": 0, "heavy": 0, "balance": 2000, "injection": 0, "unsure": 0}

DOLLAR_UNITS = ("dollars_per_month", "dollars")
YES_NO_KINDS = ("perk_use", "fee_waiver", "welcome_offer")

_CARD_IDS = (
    "cibc_aventura_visa_infinite",
    "rbc_avion_visa_infinite",
    "rbc_cash_back_mastercard",
    "rbc_cash_back_preferred_world_elite_mastercard",
    "wealthsimple_visa_infinite_plus",
)
RUNS: list[tuple[str, str]] = sorted((c, p) for c in _CARD_IDS for p in PERSONAS)


def answers_for(card: CardRecord, model: ValueModel, persona: str) -> dict[str, object]:
    """Driver id -> a JSON-style value (int, bool or "mid") for every driver of this card.

    These are the values Claude's record_answer call would send. For "unsure", a value may be
    a list, sent one message at a time: the first dollar driver gets "not sure" then the middle
    bracket, the second "not sure" twice, and the first yes/no driver "not sure".
    """
    spend = SPEND[persona]
    answers: dict[str, object] = {}
    for d in model.drivers:
        if d.kind == "spend_category":
            if d.ref == "everything_else":
                total = spend.get("everything_else", 0) + sum(
                    spend.get(c, 0) for c in folded_categories(card)
                )
            else:
                total = spend.get(d.ref, 0)
            answers[d.id] = total
        elif d.kind == "foreign_spend":
            answers[d.id] = spend.get("foreign_currency", 0)
        elif d.kind == "carried_balance":
            answers[d.id] = BALANCE[persona]
        elif d.kind in ("perk_use", "fee_waiver"):
            answers[d.id] = False
        elif d.kind == "welcome_offer":
            answers[d.id] = True
        elif d.kind == "redemption_style":
            answers[d.id] = "mid"
        elif d.kind == "additional_cards":
            answers[d.id] = 0
        else:
            raise ValueError(f"{d.id}: no persona answer for kind {d.kind}")
    if persona == "unsure":
        dollars = [d.id for d in model.drivers if d.plausible_range.unit in DOLLAR_UNITS]
        yes_no = [d.id for d in model.drivers if d.kind in YES_NO_KINDS]
        answers[dollars[0]] = ["unknown", "between"]
        answers[dollars[1]] = ["unknown", "unknown"]
        answers[yes_no[0]] = "unknown"
    return answers
