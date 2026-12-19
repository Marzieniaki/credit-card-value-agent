"""The rough brackets offered after a first "not sure" on a dollar question."""

from decimal import Decimal

from ccva.agent.brackets import CHOICES, brackets
from ccva.value_model import Range


def test_travel_brackets():
    r = Range(low=Decimal(0), typical=Decimal(150), high=Decimal(1000), unit="dollars_per_month")
    assert [(b.choice, b.label, b.uses) for b in brackets(r)] == [
        ("under", "under $150", Decimal(75)),
        ("between", "$150 to $1,000", Decimal(575)),
        ("over", "over $1,000", Decimal(1000)),
    ]


def test_balance_brackets_when_typical_is_low():
    r = Range(low=Decimal(0), typical=Decimal(0), high=Decimal(5000), unit="dollars")
    assert [b.label for b in brackets(r)] == ["under $500", "$500 to $2,000", "over $2,000"]
    assert [b.uses for b in brackets(r)] == [Decimal(250), Decimal(1250), Decimal(2000)]


def test_halves_round_up_to_whole_dollars():
    r = Range(low=Decimal(0), typical=Decimal(25), high=Decimal(100), unit="dollars_per_month")
    assert [b.uses for b in brackets(r)] == [Decimal(13), Decimal(63), Decimal(100)]


def test_choices_are_in_order():
    r = Range(low=Decimal(400), typical=Decimal(2280), high=Decimal(7800), unit="dollars_per_month")
    assert tuple(b.choice for b in brackets(r)) == CHOICES == ("under", "between", "over")
