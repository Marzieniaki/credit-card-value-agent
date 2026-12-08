"""Tests for card records: schema, the 10 validation rules in docs/DATA.md, and freshness.

Each invalid case starts from the valid fictional sample card and breaks exactly one rule.
"""

import copy
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ccva.cards import CardValidationError, freshness, load_all_cards, load_card

FIXTURES = Path(__file__).parent / "fixtures" / "cards"
SAMPLE_ID = "example_maple_rewards_visa"
TODAY = date(2026, 12, 7)


@pytest.fixture
def sample() -> dict:
    """A fresh, valid copy of the fictional points card for each test."""
    return json.loads((FIXTURES / f"{SAMPLE_ID}.json").read_text())


def cash_back_version(card: dict) -> dict:
    """Turn the sample into a valid cash-back card."""
    card = copy.deepcopy(card)
    card["reward_type"] = "cash_back"
    for rule in card["earn_rules"]:
        rule["rate_unit"] = "percent"
    card["earn_rules"][0]["rate"] = 4  # 4 % on groceries, still under the 10 % limit
    del card["points_program"]
    card["signup_bonus"]["unit"] = "dollars"
    card["signup_bonus"]["amount"] = 100
    return card


def write_card(tmp_path: Path, card: dict, filename: str | None = None) -> Path:
    path = tmp_path / f"{filename or card['id']}.json"
    path.write_text(json.dumps(card))
    return path


def assert_rejected(tmp_path: Path, card: dict, expected_text: str, filename: str | None = None):
    path = write_card(tmp_path, card, filename)
    with pytest.raises(CardValidationError) as excinfo:
        load_card(path, today=TODAY)
    message = str(excinfo.value)
    assert path.name in message, "error should name the file"
    assert expected_text in message


# --- Valid cards -------------------------------------------------------------------------


def test_sample_card_loads_with_exact_values():
    card = load_card(FIXTURES / f"{SAMPLE_ID}.json", today=TODAY)
    assert card.id == SAMPLE_ID
    assert card.annual_fee.primary == 120
    assert card.points_program.cents_per_point.mid == 1
    assert card.earn_rules[0].cap.amount == 1000
    assert card.fees.purchase_apr == Decimal("20.99")


def test_money_values_are_exact_decimals():
    card = load_card(FIXTURES / f"{SAMPLE_ID}.json", today=TODAY)
    assert str(card.fees.purchase_apr) == "20.99"


def test_cash_back_card_loads(tmp_path, sample):
    card = load_card(write_card(tmp_path, cash_back_version(sample)), today=TODAY)
    assert card.reward_type == "cash_back"
    assert card.points_program is None


def test_card_with_no_signup_bonus_and_no_perks_loads(tmp_path, sample):
    sample["signup_bonus"] = None
    sample["perks"] = []
    card = load_card(write_card(tmp_path, sample), today=TODAY)
    assert card.signup_bonus is None


# --- Rule 1: required fields, types, no unknown fields -----------------------------------


def test_rule1_missing_required_field_is_rejected(tmp_path, sample):
    del sample["annual_fee"]
    assert_rejected(tmp_path, sample, "annual_fee")


def test_rule1_unknown_field_is_rejected(tmp_path, sample):
    sample["anual_fee"] = 99  # a typo must not be silently ignored
    assert_rejected(tmp_path, sample, "anual_fee")


def test_rule1_wrong_type_is_rejected(tmp_path, sample):
    sample["annual_fee"]["primary"] = "one hundred twenty"
    assert_rejected(tmp_path, sample, "primary")


def test_rule1_invalid_json_is_rejected(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{ not json")
    with pytest.raises(CardValidationError, match="broken.json"):
        load_card(path, today=TODAY)


# --- Rule 2: id matches file name and is unique ------------------------------------------


def test_rule2_id_must_match_file_name(tmp_path, sample):
    assert_rejected(tmp_path, sample, "file name", filename="some_other_name")


def test_rule2_load_all_cards_returns_cards_by_id(tmp_path, sample):
    write_card(tmp_path, sample)
    other = copy.deepcopy(sample)
    other["id"] = "second_card"
    write_card(tmp_path, other)
    cards = load_all_cards(tmp_path, today=TODAY)
    assert sorted(cards) == [SAMPLE_ID, "second_card"]


def test_rule2_load_all_cards_rejects_a_bad_card(tmp_path, sample):
    write_card(tmp_path, sample)
    bad = copy.deepcopy(sample)
    bad["id"] = "bad_card"
    bad["network"] = "discover"
    write_card(tmp_path, bad)
    with pytest.raises(CardValidationError, match="bad_card.json"):
        load_all_cards(tmp_path, today=TODAY)


# --- Rule 3: categories -------------------------------------------------------------------


def test_rule3_unknown_category_is_rejected(tmp_path, sample):
    sample["earn_rules"][1]["category"] = "restaurants"
    assert_rejected(tmp_path, sample, "category")


def test_rule3_duplicate_category_is_rejected(tmp_path, sample):
    sample["earn_rules"][1]["category"] = "grocery"
    assert_rejected(tmp_path, sample, "more than once")


def test_rule3_missing_everything_else_rule_is_rejected(tmp_path, sample):
    sample["earn_rules"] = sample["earn_rules"][:2]
    assert_rejected(tmp_path, sample, "everything_else")


# --- Rule 4: rate unit matches reward type ------------------------------------------------


def test_rule4_percent_rate_on_points_card_is_rejected(tmp_path, sample):
    sample["earn_rules"][1]["rate_unit"] = "percent"
    assert_rejected(tmp_path, sample, "rate_unit")


def test_rule4_points_rate_on_cash_back_card_is_rejected(tmp_path, sample):
    card = cash_back_version(sample)
    card["earn_rules"][2]["rate_unit"] = "points_per_dollar"
    assert_rejected(tmp_path, card, "rate_unit")


# --- Rule 5: range checks -----------------------------------------------------------------


def test_rule5_points_rate_above_20_is_rejected(tmp_path, sample):
    sample["earn_rules"][1]["rate"] = 21
    assert_rejected(tmp_path, sample, "rate")


def test_rule5_cash_back_rate_above_10_percent_is_rejected(tmp_path, sample):
    card = cash_back_version(sample)
    card["earn_rules"][1]["rate"] = 11
    assert_rejected(tmp_path, card, "rate")


def test_rule5_rate_after_cap_is_range_checked(tmp_path, sample):
    sample["earn_rules"][0]["rate_after_cap"] = 25
    assert_rejected(tmp_path, sample, "rate")


def test_rule5_negative_rate_is_rejected(tmp_path, sample):
    sample["earn_rules"][2]["rate"] = -1
    assert_rejected(tmp_path, sample, "rate")


@pytest.mark.parametrize(
    ("section", "field", "bad_value"),
    [
        ("fees", "fx_fee_percent", 5.01),
        ("fees", "purchase_apr", 41),
        ("fees", "cash_advance_apr", -1),
        ("annual_fee", "primary", 2001),
        ("annual_fee", "additional_card", -5),
    ],
)
def test_rule5_out_of_range_fee_or_rate_is_rejected(tmp_path, sample, section, field, bad_value):
    sample[section][field] = bad_value
    assert_rejected(tmp_path, sample, field)


def test_rule5_limits_themselves_are_allowed(tmp_path, sample):
    sample["fees"]["fx_fee_percent"] = 5
    sample["fees"]["purchase_apr"] = 40
    sample["annual_fee"]["primary"] = 2000
    sample["earn_rules"][1]["rate"] = 20
    load_card(write_card(tmp_path, sample), today=TODAY)


# --- Rule 6: caps -------------------------------------------------------------------------


def test_rule6_zero_cap_amount_is_rejected(tmp_path, sample):
    sample["earn_rules"][0]["cap"]["amount"] = 0
    assert_rejected(tmp_path, sample, "amount")


def test_rule6_cap_without_rate_after_cap_is_rejected(tmp_path, sample):
    sample["earn_rules"][0]["rate_after_cap"] = None
    assert_rejected(tmp_path, sample, "rate_after_cap")


def test_rule6_unknown_cap_period_is_rejected(tmp_path, sample):
    sample["earn_rules"][0]["cap"]["period"] = "weekly"
    assert_rejected(tmp_path, sample, "period")


# --- Rule 7: ordered and non-negative ranges ----------------------------------------------


def test_rule7_point_values_out_of_order_are_rejected(tmp_path, sample):
    sample["points_program"]["cents_per_point"] = {"low": 1.0, "mid": 0.5, "high": 1.5}
    assert_rejected(tmp_path, sample, "low <= mid <= high")


def test_rule7_perk_value_low_above_high_is_rejected(tmp_path, sample):
    sample["perks"][0]["value_if_used"] = {"low": 100, "high": 50}
    assert_rejected(tmp_path, sample, "low <= high")


def test_rule7_negative_perk_value_is_rejected(tmp_path, sample):
    sample["perks"][0]["value_if_used"] = {"low": -10, "high": 50}
    assert_rejected(tmp_path, sample, "low")


def test_rule7_duplicate_perk_ids_are_rejected(tmp_path, sample):
    sample["perks"].append(copy.deepcopy(sample["perks"][0]))
    assert_rejected(tmp_path, sample, "perk id")


# --- Rule 8: points program and bonus unit match reward type ------------------------------


def test_rule8_points_card_without_points_program_is_rejected(tmp_path, sample):
    del sample["points_program"]
    assert_rejected(tmp_path, sample, "points_program")


def test_rule8_cash_back_card_with_points_program_is_rejected(tmp_path, sample):
    card = cash_back_version(sample)
    card["points_program"] = sample["points_program"]
    assert_rejected(tmp_path, card, "points_program")


def test_rule8_points_bonus_on_cash_back_card_is_rejected(tmp_path, sample):
    card = cash_back_version(sample)
    card["signup_bonus"]["unit"] = "points"
    assert_rejected(tmp_path, card, "signup_bonus")


# --- Rule 9: https sources ----------------------------------------------------------------


def test_rule9_http_source_is_rejected(tmp_path, sample):
    sample["sources"][0]["url"] = "http://example.com/terms"
    assert_rejected(tmp_path, sample, "https")


def test_rule9_at_least_one_source_is_required(tmp_path, sample):
    sample["sources"] = []
    assert_rejected(tmp_path, sample, "sources")


# --- Rule 10: dates -----------------------------------------------------------------------


def test_rule10_last_verified_in_the_future_is_rejected(tmp_path, sample):
    sample["last_verified"] = "2026-12-08"
    assert_rejected(tmp_path, sample, "future")


def test_rule10_last_verified_before_a_source_was_retrieved_is_rejected(tmp_path, sample):
    sample["sources"][0]["retrieved"] = "2026-12-02"
    assert_rejected(tmp_path, sample, "retrieved")


# --- Freshness (last-verified policy) -----------------------------------------------------


@pytest.mark.parametrize(
    ("days_old", "expected"),
    [(0, "current"), (90, "current"), (91, "aging"), (180, "aging"), (181, "stale")],
)
def test_freshness_boundaries(days_old, expected):
    card = load_card(FIXTURES / f"{SAMPLE_ID}.json", today=TODAY)  # verified 2026-12-01
    today = date.fromordinal(card.last_verified.toordinal() + days_old)
    assert freshness(card, today) == expected
