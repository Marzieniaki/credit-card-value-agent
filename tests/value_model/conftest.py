"""Fixtures for the value model tests."""

import pytest
from vm_helpers import CARDS_DIR, TODAY

from ccva.cards import load_all_cards
from ccva.cards.schema import CardRecord


@pytest.fixture(scope="session")
def real_cards() -> dict[str, CardRecord]:
    return load_all_cards(CARDS_DIR, today=TODAY)
