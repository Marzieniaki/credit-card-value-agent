"""Check a value model against its card. Rules: the design doc, "Validation rules" 1-6."""

from collections import Counter
from decimal import Decimal

from ccva.cards.schema import CardRecord
from ccva.value_model.build import build_drivers
from ccva.value_model.models import Driver, ValueModel, ValueModelError
from ccva.value_model.ranges import BALANCE_RANGE, everything_else_range, spend_range

UNIT_FOR_KIND = {
    "spend_category": "dollars_per_month",
    "foreign_spend": "dollars_per_month",
    "carried_balance": "dollars",
    "perk_use": "chance",
    "fee_waiver": "chance",
    "welcome_offer": "chance",
    "redemption_style": "cents_per_point",
    "additional_cards": "cards",
}
BOUNDS = {
    "dollars_per_month": (Decimal(0), Decimal(20000)),
    "dollars": (Decimal(0), Decimal(50000)),
    "cards": (Decimal(0), Decimal(10)),
}
MAX_QUESTION = 200


def validate_value_model(model: ValueModel, card: CardRecord) -> ValueModel:
    """Return `model` unchanged if it fits `card`; otherwise raise ValueModelError."""

    def fail(message: str) -> None:
        raise ValueModelError(f"{card.id}: {message}")

    # Rule 1: the model belongs to this card, as it is verified now.
    if model.card_id != card.id:
        fail(f"card_id {model.card_id!r} does not match the card")
    if model.card_last_verified != card.last_verified:
        fail(
            f"stale value model: card_last_verified {model.card_last_verified} but the card "
            f"was last verified {card.last_verified}; draft it again"
        )

    # Rule 2: exactly the drivers the card calls for.
    repeated = [i for i, n in Counter(d.id for d in model.drivers).items() if n > 1]
    if repeated:
        fail(f"driver repeated: {', '.join(repeated)}")
    expected = {(d.id, d.kind, d.ref) for d in build_drivers(card)}
    actual = {(d.id, d.kind, d.ref) for d in model.drivers}
    missing = sorted(i for i, _, _ in expected - actual)
    unexpected = sorted(i for i, _, _ in actual - expected)
    if missing or unexpected:
        parts = []
        if missing:
            parts.append(f"missing drivers: {', '.join(missing)}")
        if unexpected:
            parts.append(f"unexpected drivers: {', '.join(unexpected)}")
        fail("; ".join(parts))

    for driver in model.drivers:
        _check_driver(driver, card, fail)
    return model


def _check_driver(driver: Driver, card: CardRecord, fail) -> None:
    r = driver.plausible_range
    # Rule 3: the unit its kind requires.
    want = UNIT_FOR_KIND[driver.kind]
    if r.unit != want:
        fail(f"driver {driver.id}: unit {r.unit!r} should be {want!r}")

    # Rule 4: in bounds (order is already checked by Range).
    if r.unit in BOUNDS:
        lowest, highest = BOUNDS[r.unit]
        if r.low < lowest or r.high > highest:
            fail(f"driver {driver.id}: range must be within {lowest:,} to {highest:,} {r.unit}")
    elif r.unit == "chance":
        if r.low != 0 or r.high != 1:
            fail(f"driver {driver.id}: a chance range must run from 0 to 1")
    elif r.unit == "cents_per_point":
        points = card.points_program.cents_per_point
        if (r.low, r.typical, r.high) != (points.low, points.mid, points.high):
            fail(f"driver {driver.id}: range must equal the card's point values")

    # Rule 5: spend and balance ranges come from the shared table.
    if driver.kind in ("spend_category", "foreign_spend"):
        if driver.ref == "everything_else":
            table, source = everything_else_range(card), "the per-card sum of the table"
        else:
            table, source = spend_range(driver.ref), "the shared table"
        if r != table:
            fail(f"driver {driver.id}: range differs from {source}")
    if driver.kind == "carried_balance" and r != BALANCE_RANGE:
        fail(f"driver {driver.id}: range differs from the shared table")

    # Rule 6: a usable question.
    q = driver.question
    if not q or len(q) > MAX_QUESTION or not q.endswith("?") or q != q.strip() or "\n" in q:
        fail(
            f"driver {driver.id}: question must be 1 to {MAX_QUESTION} characters, end with "
            f'"?", and have no surrounding spaces or line breaks'
        )
