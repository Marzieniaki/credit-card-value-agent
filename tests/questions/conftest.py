"""Fixtures for the question selection tests: the 5 real cards and their value models."""

import pytest
from q_helpers import CARDS_DIR, MODELS_DIR, TODAY

from ccva.cards import load_all_cards
from ccva.value_model import load_all_value_models


@pytest.fixture(scope="session")
def real_cards():
    return load_all_cards(CARDS_DIR, today=TODAY)


@pytest.fixture(scope="session")
def real_models(real_cards):
    return load_all_value_models(MODELS_DIR, real_cards)
