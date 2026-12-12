"""Task 4: draft_value_model asks Claude for wording, then merges and validates. No network."""

from decimal import Decimal
from pathlib import Path

import pytest
from vm_helpers import FakeClient, answer_for

from ccva.value_model.build import build_drivers
from ccva.value_model.draft import (
    MODEL,
    DraftWording,
    DriverWording,
    build_prompt,
    draft_value_model,
)
from ccva.value_model.models import ValueModelError

AVION = "rbc_avion_visa_infinite"


def by_id(model):
    return {d.id: d for d in model.drivers}


def test_good_answer_gives_valid_model(real_cards):
    for card in real_cards.values():
        model = draft_value_model(card, FakeClient(answer_for(card)))
        assert [d.id for d in model.drivers] == [d.id for d in build_drivers(card)]
        assert (model.card_id, model.card_last_verified) == (card.id, card.last_verified)
        assert all(d.question.startswith("About ") for d in model.drivers)


def test_chance_becomes_typical(real_cards):
    card = real_cards[AVION]
    model = draft_value_model(card, FakeClient(answer_for(card, chance=0.35)))
    assert by_id(model)["perk:dashpass"].plausible_range.typical == Decimal("0.35")


def test_chance_is_rounded_to_two_places(real_cards):
    card = real_cards[AVION]
    model = draft_value_model(card, FakeClient(answer_for(card, chance=0.333333)))
    assert by_id(model)["perk:dashpass"].plausible_range.typical == Decimal("0.33")


def test_order_follows_build_order_not_claude(real_cards):
    card = real_cards[AVION]
    answer = answer_for(card)
    reversed_answer = DraftWording(drivers=list(reversed(answer.drivers)))
    model = draft_value_model(card, FakeClient(reversed_answer))
    assert [d.id for d in model.drivers] == [d.id for d in build_drivers(card)]


def test_request_settings(real_cards):
    card = real_cards[AVION]
    client = FakeClient(answer_for(card))
    draft_value_model(card, client)
    assert len(client.calls) == 1
    kw = client.calls[0]
    assert MODEL == "claude-opus-5-5"
    assert kw["model"] == MODEL and kw["output_format"] is DraftWording
    assert kw["fallbacks"] == "default"
    assert kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["output_config"] == {"effort": "low"}
    assert kw["messages"] == [{"role": "user", "content": build_prompt(card, build_drivers(card))}]


def test_prompt_says_what_everything_else_covers(real_cards):
    card = real_cards[AVION]
    prompt = build_prompt(card, build_drivers(card))
    assert "except: travel" in prompt and "grocery" in prompt and card.id in prompt
    for driver in build_drivers(card):
        assert driver.id in prompt


def _bad_answer(card, case):
    good = answer_for(card)
    first = good.drivers[0]
    dash = DriverWording(driver_id="perk:dashpass", question="Use DashPass?", typical_chance=None)
    if case == "missing":
        return answer_for(card, {"perk:dashpass": None})
    if case == "extra":
        extra = DriverWording(driver_id="perk:lounge", question="Lounge?", typical_chance=0.5)
        return DraftWording(drivers=[*good.drivers, extra])
    if case == "duplicate":
        return DraftWording(drivers=[*good.drivers, first])
    if case == "chance_1_5":
        return answer_for(card, chance=1.5)
    if case == "chance_missing_on_perk":
        return answer_for(card, {"perk:dashpass": dash})
    if case == "chance_on_spend":
        on_spend = first.model_copy(update={"typical_chance": 0.5})
        return answer_for(card, {first.driver_id: on_spend})
    if case == "bad_question":
        return answer_for(card, {first.driver_id: first.model_copy(update={"question": "x"})})
    raise AssertionError(case)


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "extra",
        "duplicate",
        "chance_1_5",
        "chance_missing_on_perk",
        "chance_on_spend",
        "bad_question",
    ],
)
def test_bad_answers_raise(real_cards, case):
    card = real_cards[AVION]
    with pytest.raises(ValueModelError):
        draft_value_model(card, FakeClient(_bad_answer(card, case)))


def test_refusal_raises(real_cards):
    card = real_cards[AVION]
    with pytest.raises(ValueModelError, match="refus"):
        draft_value_model(card, FakeClient(answer_for(card), stop_reason="refusal"))


def test_no_output_raises(real_cards):
    with pytest.raises(ValueModelError):
        draft_value_model(real_cards[AVION], FakeClient(None))


def test_value_model_package_does_not_import_anthropic():
    folder = Path(__file__).parent.parent.parent / "src" / "ccva" / "value_model"
    for path in folder.glob("*.py"):
        assert "anthropic" not in path.read_text(), path.name


def test_prompt_keeps_foreign_spending_separate(real_cards):
    # The calculator adds monthly_spend["foreign_currency"] on top of the other categories,
    # so the questions must not let a purchase be counted in both.
    card = real_cards[AVION]
    prompt = build_prompt(card, build_drivers(card))
    assert "not counting purchases charged in a foreign currency" in prompt
    assert "not counted in any other question" in prompt


def test_prompt_has_no_foreign_rule_without_a_foreign_driver():
    from vm_helpers import make_card

    card = make_card()
    prompt = build_prompt(card, build_drivers(card))
    assert "foreign currency" not in prompt.split("Rules for each question:")[1]
