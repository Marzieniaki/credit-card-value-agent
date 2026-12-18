"""Money as people read it: "$120", "$263.47", "−$120". Cents only when there are any."""

from decimal import Decimal
from fractions import Fraction

from ccva.calculator.models import round_cents

MINUS = "−"  # U+2212, the minus sign the page uses


def money_text(amount: Decimal | Fraction | int) -> str:
    cents = round_cents(amount)
    sign = MINUS if cents < 0 else ""
    text = f"{abs(cents):,.0f}" if cents == cents.to_integral_value() else f"{abs(cents):,.2f}"
    return f"{sign}${text}"


def number_text(amount: Decimal) -> str:
    """A rate without trailing zeros: 2, 0.5, 1.25, 20.99."""
    return f"{amount.normalize():f}"
