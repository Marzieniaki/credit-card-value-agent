"""Task 5: reading and writing value model files."""

from datetime import date
from decimal import Decimal

import pytest
from vm_helpers import good_model, swap

from ccva.value_model import load_all_value_models, load_value_model
from ccva.value_model.models import ValueModelError
from ccva.value_model.store import dump_value_model, needs_draft

AVION = "rbc_avion_visa_infinite"


def _with_chance(card, chance: str):
    return swap(good_model(card), "perk:dashpass", range={"typical": Decimal(chance)})


def test_round_trip_is_exact(real_cards, tmp_path):
    card = real_cards[AVION]
    model = _with_chance(card, "0.35")
    path = tmp_path / f"{AVION}.json"
    path.write_text(dump_value_model(model), encoding="utf-8")
    loaded = load_value_model(path, card)
    assert loaded == model
    assert loaded.drivers[4].plausible_range.typical == Decimal("0.35")
    text = path.read_text(encoding="utf-8")
    assert text.endswith("}\n") and '\n  "card_id"' in text


def test_load_rejects_bad_json_naming_the_file(real_cards, tmp_path):
    path = tmp_path / f"{AVION}.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueModelError, match=f"{AVION}.json"):
        load_value_model(path, real_cards[AVION])


def test_load_rejects_an_invalid_model_naming_the_file(real_cards, tmp_path):
    card = real_cards[AVION]
    path = tmp_path / f"{AVION}.json"
    path.write_text(dump_value_model(swap(good_model(card), "spend:travel", question="")))
    with pytest.raises(ValueModelError, match=f"{AVION}.json.*question"):
        load_value_model(path, card)


def test_load_all(real_cards, tmp_path):
    for card in real_cards.values():
        (tmp_path / f"{card.id}.json").write_text(dump_value_model(good_model(card)))
    models = load_all_value_models(tmp_path, real_cards)
    assert set(models) == set(real_cards)


def test_load_all_missing_file_names_card(real_cards, tmp_path):
    with pytest.raises(ValueModelError, match="cibc_aventura_visa_infinite"):
        load_all_value_models(tmp_path, real_cards)


def test_needs_draft(real_cards, tmp_path):
    card = real_cards[AVION]
    path = tmp_path / f"{AVION}.json"
    assert needs_draft(card, path)
    path.write_text(dump_value_model(good_model(card)))
    assert not needs_draft(card, path)
    stale = good_model(card).model_copy(update={"card_last_verified": date(2026, 1, 1)})
    path.write_text(dump_value_model(stale))
    assert needs_draft(card, path)
    path.write_text("{not json")
    assert needs_draft(card, path)
