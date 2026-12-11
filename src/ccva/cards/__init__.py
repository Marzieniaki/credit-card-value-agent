"""Load and validate card records, and report how fresh they are."""

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from ccva.cards.schema import CardRecord

__all__ = ["CardRecord", "CardValidationError", "freshness", "load_all_cards", "load_card"]

Freshness = Literal["current", "aging", "stale"]
CURRENT_MAX_DAYS = 90
AGING_MAX_DAYS = 180


class CardValidationError(ValueError):
    """A card record broke a rule in docs/DATA.md. The message names the file and the rule."""


def load_card(path: Path, today: date | None = None) -> CardRecord:
    """Read one card file and check every rule. Raises CardValidationError."""
    today = today or date.today()
    path = Path(path)
    try:
        card = CardRecord.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise CardValidationError(f"{path.name}: {_describe(exc)}") from exc

    # Rule 2: the id is the file name, which also makes ids unique within a folder.
    if card.id != path.stem:
        raise CardValidationError(f"{path.name}: id {card.id!r} does not match the file name")
    # Rule 10 (part 2): needs today's date, so it is checked here rather than in the schema.
    if card.last_verified > today:
        raise CardValidationError(
            f"{path.name}: last_verified {card.last_verified} is in the future"
        )
    return card


def load_all_cards(directory: Path, today: date | None = None) -> dict[str, CardRecord]:
    """Load every *.json card in a folder, keyed by id. Any invalid card stops the load."""
    cards = [load_card(path, today) for path in sorted(Path(directory).glob("*.json"))]
    return {card.id: card for card in cards}


def freshness(card: CardRecord, today: date) -> Freshness:
    """Current up to 90 days after last_verified, aging up to 180, stale after that."""
    age_days = (today - card.last_verified).days
    if age_days <= CURRENT_MAX_DAYS:
        return "current"
    if age_days <= AGING_MAX_DAYS:
        return "aging"
    return "stale"


def _describe(exc: ValidationError) -> str:
    """Turn Pydantic's error list into one readable line per problem."""
    parts = []
    for error in exc.errors():
        location = ".".join(str(item) for item in error["loc"]) or "record"
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts)
