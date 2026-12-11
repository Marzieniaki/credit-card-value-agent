"""The 5 real cards against the hand-worked cases in tests/hand_checks/<card_id>.md."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ccva.calculator import BreakEven, MoneyRange, calculate
from ccva.cards import load_card

TODAY = date(2026, 12, 11)
CARDS = Path(__file__).parent.parent.parent / "data" / "cards"

# (card_id, persona): (year1, year2_plus, break_even), each as low / mid / high.
HAND = {
    ("rbc_cash_back_mastercard", "light"): (
        ("220.00",) * 3,
        ("120.00",) * 3,
        ("0.00",) * 3,
    ),
    ("rbc_cash_back_mastercard", "heavy"): (
        ("541.00",) * 3,
        ("441.00",) * 3,
        ("0.00",) * 3,
    ),
    ("rbc_cash_back_preferred_world_elite_mastercard", "light"): (
        ("424.80",) * 3,
        ("124.80",) * 3,
        ("490.20",) * 3,
    ),
    ("rbc_cash_back_preferred_world_elite_mastercard", "heavy"): (
        ("1188.00",) * 3,
        ("888.00",) * 3,
        ("577.38",) * 3,
    ),
    ("wealthsimple_visa_infinite_plus", "light"): (
        ("34.62",) * 3,
        ("0.00",) * 3,
        ("1000.00",) * 3,
    ),
    ("wealthsimple_visa_infinite_plus", "heavy"): (
        ("1009.50",) * 3,
        ("852.00",) * 3,
        ("1065.93",) * 3,
    ),
    ("cibc_aventura_visa_infinite", "light"): (
        ("247.00", "494.00", "1126.32"),
        ("-67.00", "5.00", "189.32"),
        ("1930.56", "965.28", "423.37"),
    ),
    ("cibc_aventura_visa_infinite", "heavy"): (
        ("424.00", "938.00", "2253.84"),
        ("110.00", "449.00", "1316.84"),
        ("2707.43", "1146.51", "463.07"),
    ),
    ("rbc_avion_visa_infinite", "light"): (
        ("215.00", "550.00", "1441.10"),
        ("-60.00", "0.00", "159.60"),
        ("2000.00", "1000.00", "429.18"),
    ),
    ("rbc_avion_visa_infinite", "heavy"): (
        ("362.00", "934.00", "2455.52"),
        ("87.00", "384.00", "1174.02"),
        ("2811.59", "1154.76", "449.76"),
    ),
}


def as_range(values) -> MoneyRange:
    low, mid, high = (Decimal(v) for v in values)
    return MoneyRange(low=low, mid=mid, high=high)


def test_every_real_card_has_hand_cases():
    card_ids = {path.stem for path in CARDS.glob("*.json")}
    assert {card_id for card_id, _ in HAND} == card_ids


@pytest.mark.parametrize(("card_id", "persona"), sorted(HAND))
def test_real_card_hand_check(card_id, persona, request):
    card = load_card(CARDS / f"{card_id}.json", today=TODAY)
    profile = request.getfixturevalue(f"{persona}_profile")
    year1, year2_plus, break_even = HAND[(card_id, persona)]

    result = calculate(card, profile, TODAY)

    assert result.year1 == as_range(year1)
    assert result.year2_plus == as_range(year2_plus)
    low, mid, high = (Decimal(v) for v in break_even)
    assert result.break_even == BreakEven(low=low, mid=mid, high=high)
