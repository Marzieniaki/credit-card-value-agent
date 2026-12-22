"""The welcome_offer driver: one yes/no question per card with a new-cardholder offer."""

from vm_helpers import CARDS_DIR

from ccva.value_model import load_all_value_models
from ccva.value_model.build import build_drivers

VALUE_MODELS_DIR = CARDS_DIR.parent / "value_models"
BEFORE_WELCOME = ("carried_balance", "perk_use", "fee_waiver")


def test_every_card_gets_welcome_offer_driver(real_cards):
    for card in real_cards.values():
        drivers = build_drivers(card)
        index = next(i for i, d in enumerate(drivers) if d.id == "welcome_offer")
        d = drivers[index]
        assert (d.kind, d.ref, d.plausible_range.unit) == ("welcome_offer", None, "chance")
        last_before = max(i for i, x in enumerate(drivers) if x.kind in BEFORE_WELCOME)
        assert index == last_before + 1


def test_no_offer_no_welcome_driver(real_cards):
    card = real_cards["rbc_cash_back_mastercard"]
    bare = card.model_copy(update={"intro_rates": [], "signup_bonuses": []})
    assert all(d.id != "welcome_offer" for d in build_drivers(bare))


def test_value_models_load_with_welcome_offer(real_cards):
    models = load_all_value_models(VALUE_MODELS_DIR, real_cards)
    for card_id, model in models.items():
        welcome = next(d for d in model.drivers if d.id == "welcome_offer")
        assert welcome.question.endswith("?")
        assert real_cards[card_id].name in welcome.question
        assert len(welcome.question) <= 200


def test_welcome_question_says_not_had_recently(real_cards):
    for card_id, model in load_all_value_models(VALUE_MODELS_DIR, real_cards).items():
        q = next(d for d in model.drivers if d.id == "welcome_offer").question
        assert q.startswith(f"Would you be a new cardholder for the {real_cards[card_id].name} ")
        assert "(meaning you haven't had it recently)" in q
        assert q.endswith("?") and len(q) <= 200
