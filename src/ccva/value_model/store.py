"""Read and write value model files: data/value_models/<card_id>.json."""

from pathlib import Path

from pydantic import ValidationError

from ccva.cards.schema import CardRecord
from ccva.value_model.models import ValueModel, ValueModelError
from ccva.value_model.validate import validate_value_model


def dump_value_model(model: ValueModel) -> str:
    """Pretty JSON (2-space indent, schema key order, trailing newline) for easy diffs."""
    return model.model_dump_json(indent=2) + "\n"


def _read(path: Path) -> ValueModel:
    return ValueModel.model_validate_json(Path(path).read_text(encoding="utf-8"))


def load_value_model(path: Path, card: CardRecord) -> ValueModel:
    """Read one file and check it against its card. Raises ValueModelError naming the file."""
    path = Path(path)
    try:
        return validate_value_model(_read(path), card)
    except (OSError, ValidationError, ValueModelError) as exc:
        raise ValueModelError(f"{path.name}: {exc}") from exc


def load_all_value_models(folder: Path, cards: dict[str, CardRecord]) -> dict[str, ValueModel]:
    """One validated model per card, keyed by card id. A missing file names its card."""
    models = {}
    for card_id, card in cards.items():
        path = Path(folder) / f"{card_id}.json"
        if not path.exists():
            raise ValueModelError(f"{card_id}: no value model file at {path}")
        models[card_id] = load_value_model(path, card)
    return models


def needs_draft(card: CardRecord, path: Path) -> bool:
    """True if the file is missing, unreadable, or was drafted for an older card version."""
    try:
        return _read(path).card_last_verified != card.last_verified
    except (OSError, ValidationError):
        return True
