"""Task 6: every card has a committed value model that passes validation today."""

from vm_helpers import CARDS_DIR

from ccva.value_model import load_all_value_models

VALUE_MODELS_DIR = CARDS_DIR.parent / "value_models"


def test_committed_models_are_valid(real_cards):
    models = load_all_value_models(VALUE_MODELS_DIR, real_cards)
    assert set(models) == set(real_cards)
