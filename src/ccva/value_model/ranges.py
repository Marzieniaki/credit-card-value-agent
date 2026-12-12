"""Shared spend and balance ranges, the same for every card.

These are rough, round planning numbers for one Canadian cardholder, in dollars a month,
not statistics. Their only job is to tell question selection how far each answer could
plausibly swing; the user's real answers replace them.

A card's `everything_else` range is the "other" row plus every category row the card has
no spend driver for, because the calculator puts that spending into `everything_else`.
`foreign_currency` is never folded in: every card it affects gets its own driver.
"""

from decimal import Decimal
from typing import get_args

from ccva.cards.schema import CardRecord, Category
from ccva.value_model.models import Range

SPEND_RANGES: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    name: (Decimal(low), Decimal(typical), Decimal(high))
    for name, (low, typical, high) in {
        "grocery": (200, 600, 1500),
        "dining": (0, 200, 800),
        "gas": (0, 200, 600),
        "transit": (0, 100, 300),
        "travel": (0, 150, 1000),
        "recurring_bills": (0, 200, 800),
        "drugstore": (0, 50, 300),
        "entertainment": (0, 100, 400),
        "streaming": (0, 30, 100),
        "foreign_currency": (0, 100, 1000),
        "other": (200, 800, 3000),
    }.items()
}

BALANCE_RANGE = Range(low=Decimal(0), typical=Decimal(0), high=Decimal(5000), unit="dollars")

_NEVER_FOLDED = {"foreign_currency", "everything_else"}


def _monthly(low: Decimal, typical: Decimal, high: Decimal) -> Range:
    return Range(low=low, typical=typical, high=high, unit="dollars_per_month")


def spend_range(category: Category) -> Range:
    """The table range for one category (not `everything_else`, which is per card)."""
    if category == "everything_else":
        raise ValueError("everything_else depends on the card: use everything_else_range")
    return _monthly(*SPEND_RANGES[category])


def spend_driver_categories(card: CardRecord) -> set[str]:
    """Categories that get their own spend driver: earn rules and chosen-category options."""
    categories = {rule.category for rule in card.earn_rules}
    for choice in card.chosen_categories:
        categories.update(choice.options)
    return categories


def folded_categories(card: CardRecord) -> list[Category]:
    """Table categories this card has no driver for, so they land in `everything_else`."""
    own = spend_driver_categories(card)
    return [
        category
        for category in get_args(Category)
        if category not in _NEVER_FOLDED and category not in own
    ]


def everything_else_range(card: CardRecord) -> Range:
    """The "other" row plus every folded category row, summed low / typical / high."""
    rows = [SPEND_RANGES["other"]] + [SPEND_RANGES[c] for c in folded_categories(card)]
    return _monthly(*(sum(row[i] for row in rows) for i in range(3)))
