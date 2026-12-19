"""Rough brackets for a dollar question the person isn't sure about.

The first "not sure" on a dollar question gets one follow-up offering three brackets built
from the driver's plausible range. Code works out each bracket's label and the value it uses;
Claude only words the question.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from ccva.value_model import Range

Choice = Literal["under", "between", "over"]
CHOICES: tuple[Choice, ...] = ("under", "between", "over")


@dataclass(frozen=True)
class Bracket:
    choice: Choice
    label: str
    uses: Decimal


def _whole(amount: Decimal) -> Decimal:
    """Rounded to whole dollars, halves up."""
    return amount.quantize(Decimal(1), rounding=ROUND_HALF_UP)


def _dollars(amount: Decimal) -> str:
    return f"${_whole(amount):,}"


def brackets(r: Range) -> list[Bracket]:
    """Under, between and over two cut points, each with the value it uses.

    The cut points are the range's typical and high values. When typical equals low (a carried
    balance: 0 / 0 / 5,000), they are a tenth and two fifths of high instead, so all three
    brackets differ. "under" uses the middle of low and the first cut, "between" the middle of
    the two cuts, and "over" the second cut."""
    if r.low < r.typical:
        a, b = r.typical, r.high
    else:
        a, b = r.high / 10, r.high * 2 / 5
    a, b = _whole(a), _whole(b)
    return [
        Bracket("under", f"under {_dollars(a)}", _whole((r.low + a) / 2)),
        Bracket("between", f"{_dollars(a)} to {_dollars(b)}", _whole((a + b) / 2)),
        Bracket("over", f"over {_dollars(b)}", b),
    ]
