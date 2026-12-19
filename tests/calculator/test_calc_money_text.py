"""Money as people read it: cents only when there are any (Piggy Bank design)."""

from decimal import Decimal

import pytest

from ccva.calculator.money_text import money_text


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        ("0", "$0"),
        ("0.5", "$0.50"),
        ("120.00", "$120"),
        ("263.47", "$263.47"),
        ("1234", "$1,234"),
        ("-120", "−$120"),
        ("-0.00", "$0"),
        ("-0.004", "$0"),
        ("1049.495", "$1,049.50"),
        ("80000", "$80,000"),
    ],
)
def test_money_text(amount, text):
    assert money_text(Decimal(amount)) == text
