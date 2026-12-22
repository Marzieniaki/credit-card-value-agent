"""What a card costs, and what its perks are worth: rules R8–R11 of the calculator design.

Costs are negative. Nothing is rounded here; calculate() rounds each line.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from ccva.calculator.models import BreakdownLine, MoneyRange, SpendingProfile
from ccva.calculator.money_text import money_text, number_text
from ccva.cards.schema import PERIODS_PER_YEAR, CardRecord

ZERO = Decimal(0)


@dataclass(frozen=True)
class CostLine:
    key: str
    label: str
    kind: Literal["fee", "fx_fee", "interest"]
    year1: Decimal
    year2_plus: Decimal
    basis: str
    note: str = ""
    working: str = ""


def _card_fee(card: CardRecord, profile: SpendingProfile) -> CostLine:
    """The primary card's fee, less the best waiver the user meets (R8)."""
    fee = card.card_fee
    periods = PERIODS_PER_YEAR[fee.period]
    met = [w.waived_amount for w in fee.waivers if w.id in profile.fee_waivers_met]
    waived = min(max(met, default=ZERO), fee.amount)
    yearly = (fee.amount - waived) * periods
    notes = []
    if waived:
        notes.append(f"Fee waiver applied: ${waived * periods:,.2f} a year.")
    first_year_free = fee.first_year_waived and profile.welcome_offer_eligible
    if first_year_free:
        notes.append("No fee in the first year.")
    if fee.amount == 0:
        working = ""
    elif fee.period == "monthly":
        working = f"{money_text(fee.amount)} a month × 12 = {money_text(fee.amount * 12)}"
    else:
        working = f"{money_text(fee.amount)} a year"
    if waived and fee.amount:
        working += f", less a {money_text(waived * periods)} waiver = {money_text(yearly)}"
    return CostLine(
        key="card_fee",
        label="Card fee",
        kind="fee",
        year1=ZERO if first_year_free else -yearly,
        year2_plus=-yearly,
        basis="card_term",
        note=" ".join(notes),
        working=working,
    )


def cost_lines(card: CardRecord, profile: SpendingProfile) -> list[CostLine]:
    """Card fee (always), extra-card fees, the FX fee and interest (only when they apply)."""
    lines = [_card_fee(card, profile)]

    fee = card.card_fee
    if profile.additional_cards > 0:
        extra = fee.additional_card * PERIODS_PER_YEAR[fee.period] * profile.additional_cards
        lines.append(
            CostLine(
                key="additional_cards",
                label=f"Extra cards ({profile.additional_cards})",
                kind="fee",
                year1=-extra,
                year2_plus=-extra,
                basis="card_term",
                working=(
                    f"{money_text(fee.additional_card * PERIODS_PER_YEAR[fee.period])} a year × "
                    f"{profile.additional_cards} card{'' if profile.additional_cards == 1 else 's'}"
                    f" = {money_text(extra)}"
                ),
            )
        )

    foreign = profile.spend("foreign_currency")
    if foreign > 0 and card.fees.fx_fee_percent > 0:
        fx = 12 * foreign * card.fees.fx_fee_percent / 100
        lines.append(
            CostLine(
                key="fx_fee",
                label="Foreign currency fee",
                kind="fx_fee",
                year1=-fx,
                year2_plus=-fx,
                basis="card_term",
                note=f"{card.fees.fx_fee_percent}% on ${foreign * 12:,.2f} of foreign spending.",
                working=(
                    f"{number_text(card.fees.fx_fee_percent)}% × {money_text(foreign * 12)} "
                    f"of foreign spending a year = {money_text(fx)}"
                ),
            )
        )

    if profile.carried_balance > 0:
        interest = profile.carried_balance * card.fees.purchase_apr / 100
        lines.append(
            CostLine(
                key="interest",
                label="Interest on carried balance",
                kind="interest",
                year1=-interest,
                year2_plus=-interest,
                basis="user_given",
                note=(
                    f"${profile.carried_balance:,.2f} carried all year at "
                    f"{card.fees.purchase_apr}% purchase APR."
                ),
                working=(
                    f"{money_text(profile.carried_balance)} carried all year × "
                    f"{number_text(card.fees.purchase_apr)}% = {money_text(interest)}"
                ),
            )
        )
    return lines


def perk_lines(card: CardRecord, profile: SpendingProfile) -> list[BreakdownLine]:
    """One line per perk that counts: automatic perks, and perks the user said they use (R11)."""
    lines = []
    for perk in card.perks:
        if perk.requires_user_confirmation and perk.id not in profile.perks_used:
            continue
        low, high = perk.value_if_used.low, perk.value_if_used.high
        value = MoneyRange(low=low, mid=(low + high) / 2, high=high)
        lines.append(
            BreakdownLine(
                key=f"perk:{perk.id}",
                label=perk.name,
                kind="perk",
                year1=value,
                year2_plus=value,
                basis="assumption",
                note=perk.description,
                working=(
                    ""
                    if high == 0
                    else f"worth {money_text(low)} a year to you"
                    if low == high
                    else f"worth {money_text(low)} to {money_text(high)} a year to you; "
                    f"we count the middle, {money_text(value.mid)}"
                ),
            )
        )
    return lines
