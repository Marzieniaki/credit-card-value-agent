"""Task 1: answers are checked against the value model."""

from decimal import Decimal

import pytest

from ccva.questions.answers import AnswerError, Answers, check_answers

AVION = "rbc_avion_visa_infinite"


@pytest.fixture
def avion(real_models):
    return real_models[AVION]


def mid_cents(model) -> Decimal:
    return next(d for d in model.drivers if d.id == "redemption_style").plausible_range.typical


def test_good_answers_pass(avion):
    answers = Answers(
        known={
            "spend:travel": Decimal(300),
            "perk:dashpass": Decimal(1),
            "redemption_style": mid_cents(avion),
            "additional_cards": Decimal(2),
            "carried_balance": Decimal(0),
        },
        dont_know=frozenset({"spend:everything_else"}),
    )
    assert check_answers(avion, answers) == answers


def test_empty_answers_pass(avion):
    assert check_answers(avion, Answers()) == Answers()


def test_spend_outside_plausible_range_is_fine(avion):
    answers = Answers(known={"spend:travel": Decimal(5000)})
    assert check_answers(avion, answers) == answers


@pytest.mark.parametrize(
    "known, dont_know, driver_id",
    [
        ({"spend:grocery": 100}, set(), "spend:grocery"),
        ({"waiver:assets_100k": 1}, set(), "waiver:assets_100k"),
        ({"perk:dashpass": 1}, {"perk:dashpass"}, "perk:dashpass"),
        ({"spend:travel": 20001}, set(), "spend:travel"),
        ({"spend:travel": -1}, set(), "spend:travel"),
        ({"carried_balance": 50001}, set(), "carried_balance"),
        ({"perk:dashpass": Decimal("0.5")}, set(), "perk:dashpass"),
        ({"additional_cards": Decimal("1.5")}, set(), "additional_cards"),
        ({"additional_cards": 11}, set(), "additional_cards"),
        ({}, {"perk:lounge"}, "perk:lounge"),
    ],
    ids=[
        "unknown_driver",
        "driver_from_another_card",
        "known_and_dont_know",
        "spend_above_bound",
        "negative_spend",
        "balance_above_bound",
        "yes_no_must_be_0_or_1",
        "extra_cards_fraction",
        "extra_cards_above_bound",
        "unknown_dont_know_id",
    ],
)
def test_bad_answers(avion, known, dont_know, driver_id):
    answers = Answers(
        known={k: Decimal(v) for k, v in known.items()}, dont_know=frozenset(dont_know)
    )
    with pytest.raises(AnswerError, match=driver_id):
        check_answers(avion, answers)


def test_redemption_must_be_a_card_level(avion):
    answers = Answers(known={"redemption_style": mid_cents(avion) + Decimal("0.1")})
    with pytest.raises(AnswerError, match="redemption_style"):
        check_answers(avion, answers)


def test_answers_are_frozen():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Answers(known={}, extra=1)
