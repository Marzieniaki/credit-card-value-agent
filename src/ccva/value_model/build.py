"""Build a card's full driver list from its card record, with no AI.

Each driver kind maps onto one field of the calculator's SpendingProfile, so an answer can be
turned straight into a profile. Questions are left blank; Claude words them later.
"""

from decimal import Decimal

from ccva.cards.schema import CardRecord
from ccva.value_model.models import Driver, Kind, Range
from ccva.value_model.ranges import BALANCE_RANGE, everything_else_range, spend_range

# Placeholder until Claude guesses how likely a "yes" is; low and high are fixed.
CHANCE_PLACEHOLDER = Range(low=Decimal(0), typical=Decimal("0.5"), high=Decimal(1), unit="chance")
EXTRA_CARDS_RANGE = Range(low=Decimal(0), typical=Decimal(0), high=Decimal(3), unit="cards")


def _driver(id: str, kind: Kind, ref: str | None, plausible_range: Range) -> Driver:
    return Driver(id=id, kind=kind, ref=ref, question="", plausible_range=plausible_range)


def _spend(card: CardRecord, category: str) -> Driver:
    if category == "everything_else":
        plausible = everything_else_range(card)
    else:
        plausible = spend_range(category)
    return _driver(f"spend:{category}", "spend_category", category, plausible)


def build_drivers(card: CardRecord) -> list[Driver]:
    """Every driver the card calls for, in the order the design fixes."""
    categories = [r.category for r in card.earn_rules if r.category != "foreign_currency"]
    for choice in card.chosen_categories:
        categories += choice.options
    # Two choices may share an option; it still gets one driver (order kept).
    categories = list(dict.fromkeys(categories))
    drivers = [_spend(card, category) for category in categories]

    has_foreign_rule = any(r.category == "foreign_currency" for r in card.earn_rules)
    if card.fees.fx_fee_percent > 0 or has_foreign_rule:
        drivers.append(
            _driver(
                "spend:foreign_currency",
                "foreign_spend",
                "foreign_currency",
                spend_range("foreign_currency"),
            )
        )
    drivers.append(_driver("carried_balance", "carried_balance", None, BALANCE_RANGE))
    drivers += [
        _driver(f"perk:{perk.id}", "perk_use", perk.id, CHANCE_PLACEHOLDER)
        for perk in card.perks
        if perk.requires_user_confirmation
    ]
    drivers += [
        _driver(f"waiver:{waiver.id}", "fee_waiver", waiver.id, CHANCE_PLACEHOLDER)
        for waiver in card.card_fee.waivers
    ]
    if card.signup_bonuses or card.intro_rates or card.card_fee.first_year_waived:
        drivers.append(_driver("welcome_offer", "welcome_offer", None, CHANCE_PLACEHOLDER))
    if card.points_program is not None:
        points = card.points_program.cents_per_point
        drivers.append(
            _driver(
                "redemption_style",
                "redemption_style",
                None,
                Range(low=points.low, typical=points.mid, high=points.high, unit="cents_per_point"),
            )
        )
    if card.card_fee.additional_card > 0:
        drivers.append(_driver("additional_cards", "additional_cards", None, EXTRA_CARDS_RANGE))
    return drivers
