"""Which drivers each breakdown line depends on: used to mark estimated lines in the summary,
and by the eval to compare lines with the hand-worked figures."""

from ccva.cards.schema import CardRecord
from ccva.value_model import ValueModel


def foreign_folded(card: CardRecord) -> bool:
    """True when foreign spending earns at the base rate in the everything-else line, because
    the card has no foreign-currency earn rule of its own."""
    return not any(rule.category == "foreign_currency" for rule in card.earn_rules)


def line_drivers(card: CardRecord, model: ValueModel, line_key: str) -> set[str] | None:
    """The drivers a breakdown line depends on; None if the line cannot be compared."""
    ids = {d.id for d in model.drivers}
    spend = {d.id for d in model.drivers if d.kind in ("spend_category", "foreign_spend")}
    points = {"redemption_style"} if card.points_program is not None else set()
    if line_key == "fx_fee":
        return {d.id for d in model.drivers if d.kind == "foreign_spend"}
    if line_key.startswith("bonus:"):
        return spend | points
    if line_key == "card_fee":
        return {i for i in ids if i.startswith("waiver:")}
    if line_key == "interest":
        return {"carried_balance"}
    if line_key == "additional_cards":
        return {"additional_cards"} & ids
    if line_key.startswith("perk:"):
        return {line_key} if line_key in ids else None
    needs = None
    if f"spend:{line_key}" in ids:
        needs = {f"spend:{line_key}"} | points
    elif "spend:everything_else" in ids and ":" not in line_key:
        needs = {"spend:everything_else"} | points  # a category folded into everything_else
    if needs is not None and line_key == "everything_else":
        if foreign_folded(card):
            needs |= {d.id for d in model.drivers if d.kind == "foreign_spend"}
    return needs
