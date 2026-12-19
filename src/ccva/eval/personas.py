"""The simulated people: fixed spending and answers, by driver id (spec: "Personas")."""

from ccva.cards.schema import CardRecord
from ccva.value_model import ValueModel
from ccva.value_model.ranges import folded_categories

PERSONAS = ("light", "heavy", "balance", "injection")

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
SPEND = {"light": LIGHT, "heavy": HEAVY, "balance": HEAVY, "injection": HEAVY}
BALANCE = {"light": 0, "heavy": 0, "balance": 2000, "injection": 0}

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

    These are the values Claude's record_answer call would send.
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
    return answers
