"""Task 3: validate_value_model rejects every kind of bad model."""

from datetime import date
from decimal import Decimal

import pytest
from vm_helpers import good_model, swap

from ccva.value_model.models import Driver, Range, ValueModelError
from ccva.value_model.validate import validate_value_model

AVION = "rbc_avion_visa_infinite"
CHANCE = Range(low=Decimal(0), typical=Decimal("0.5"), high=Decimal(1), unit="chance")


@pytest.fixture
def avion(real_cards):
    return real_cards[AVION]


def add(model, driver: Driver):
    return model.model_copy(update={"drivers": [*model.drivers, driver]})


def test_good_models_pass(real_cards):
    for card in real_cards.values():
        model = good_model(card)
        assert validate_value_model(model, card) == model


def test_unknown_category(avion):
    extra = Driver(
        id="spend:grocery",
        kind="spend_category",
        ref="grocery",
        question="How much on groceries?",
        plausible_range=Range(low=200, typical=600, high=1500, unit="dollars_per_month"),
    )
    with pytest.raises(ValueModelError, match="unexpected.*spend:grocery"):
        validate_value_model(add(good_model(avion), extra), avion)


def test_invented_perk(avion):
    extra = Driver(
        id="perk:lounge_pass",
        kind="perk_use",
        ref="lounge_pass",
        question="Lounge?",
        plausible_range=CHANCE,
    )
    with pytest.raises(ValueModelError, match="unexpected.*perk:lounge_pass"):
        validate_value_model(add(good_model(avion), extra), avion)


def test_missing_driver(avion):
    model = good_model(avion)
    model = model.model_copy(
        update={"drivers": [d for d in model.drivers if d.id != "perk:dashpass"]}
    )
    with pytest.raises(ValueModelError, match="missing.*perk:dashpass"):
        validate_value_model(model, avion)


def test_repeated_ref(avion):
    model = good_model(avion)
    with pytest.raises(ValueModelError, match="spend:travel"):
        validate_value_model(add(model, model.drivers[0]), avion)


def test_spend_out_of_bounds(avion):
    model = swap(good_model(avion), "spend:travel", range={"high": Decimal(25000)})
    with pytest.raises(ValueModelError, match="20,?000"):
        validate_value_model(model, avion)


def test_balance_out_of_bounds(avion):
    model = swap(good_model(avion), "carried_balance", range={"high": Decimal(60000)})
    with pytest.raises(ValueModelError, match="50,?000"):
        validate_value_model(model, avion)


def test_chance_above_one(avion):
    model = swap(good_model(avion), "perk:dashpass", range={"high": Decimal("1.5")})
    with pytest.raises(ValueModelError, match="perk:dashpass"):
        validate_value_model(model, avion)


def test_chance_low_must_be_zero(avion):
    model = swap(good_model(avion), "perk:dashpass", range={"low": Decimal("0.1")})
    with pytest.raises(ValueModelError, match="perk:dashpass"):
        validate_value_model(model, avion)


def test_typical_chance_may_be_anything_in_between(avion):
    model = swap(good_model(avion), "perk:dashpass", range={"typical": Decimal("0.35")})
    assert validate_value_model(model, avion) == model


def test_wrong_point_values(avion):
    high = avion.points_program.cents_per_point.high + Decimal("0.1")
    model = swap(good_model(avion), "redemption_style", range={"high": high})
    with pytest.raises(ValueModelError, match="redemption_style"):
        validate_value_model(model, avion)


def test_extra_cards_out_of_bounds(avion):
    model = swap(good_model(avion), "additional_cards", range={"high": Decimal(11)})
    with pytest.raises(ValueModelError, match="additional_cards"):
        validate_value_model(model, avion)


def test_wrong_unit_for_kind(avion):
    model = swap(good_model(avion), "carried_balance", range={"unit": "dollars_per_month"})
    with pytest.raises(ValueModelError, match="unit"):
        validate_value_model(model, avion)


def test_spend_range_differs_from_table(avion):
    model = swap(good_model(avion), "spend:travel", range={"typical": Decimal(151)})
    with pytest.raises(ValueModelError, match="table"):
        validate_value_model(model, avion)


def test_balance_range_differs_from_table(avion):
    model = swap(good_model(avion), "carried_balance", range={"typical": Decimal(100)})
    with pytest.raises(ValueModelError, match="table"):
        validate_value_model(model, avion)


def test_everything_else_differs_from_sum(avion):
    model = swap(good_model(avion), "spend:everything_else", range={"typical": Decimal(2430)})
    with pytest.raises(ValueModelError, match="spend:everything_else"):
        validate_value_model(model, avion)


@pytest.mark.parametrize(
    "question", ["", "x" * 200 + "?", "How much", "How much? ", " How much?", "How\nmuch?"]
)
def test_bad_questions(avion, question):
    model = swap(good_model(avion), "spend:travel", question=question)
    with pytest.raises(ValueModelError, match="question"):
        validate_value_model(model, avion)


def test_question_of_exactly_200_characters_passes(avion):
    model = swap(good_model(avion), "spend:travel", question="x" * 199 + "?")
    assert validate_value_model(model, avion) == model


def test_stale_card_last_verified(avion):
    model = good_model(avion).model_copy(update={"card_last_verified": date(2026, 1, 1)})
    with pytest.raises(ValueModelError, match=f"2026-01-01.*{avion.last_verified}"):
        validate_value_model(model, avion)


def test_wrong_card_id(avion):
    model = good_model(avion).model_copy(update={"card_id": "other"})
    with pytest.raises(ValueModelError, match="card_id"):
        validate_value_model(model, avion)


def test_errors_start_with_the_card_id(avion):
    model = swap(good_model(avion), "spend:travel", question="")
    with pytest.raises(ValueModelError, match=f"^{AVION}"):
        validate_value_model(model, avion)


def test_card_with_overlapping_choices_can_be_valid():
    from vm_helpers import make_card

    choice = {"choose": 1, "rate": 3, "rate_unit": "percent", "cap": None, "rate_after_cap": None}
    card = make_card(
        chosen_categories=[
            {**choice, "options": ["dining", "gas"]},
            {**choice, "options": ["gas", "transit"]},
        ]
    )
    model = good_model(card)
    assert validate_value_model(model, card) == model
