"""Tests for card records: schema, the 15 validation rules in docs/DATA.md, and freshness.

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
    card["signup_bonuses"][0]["unit"] = "dollars"
    card["signup_bonuses"][0]["amount"] = 100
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
    assert card.card_fee.amount == 120
    assert card.card_fee.period == "annual"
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
    sample["signup_bonuses"] = []
    sample["perks"] = []
    card = load_card(write_card(tmp_path, sample), today=TODAY)
    assert card.signup_bonuses == []


# --- Rule 1: required fields, types, no unknown fields -----------------------------------


def test_rule1_missing_required_field_is_rejected(tmp_path, sample):
    del sample["card_fee"]
    assert_rejected(tmp_path, sample, "card_fee")


def test_rule1_unknown_field_is_rejected(tmp_path, sample):
    sample["anual_fee"] = 99  # a typo must not be silently ignored
    assert_rejected(tmp_path, sample, "anual_fee")


def test_rule1_wrong_type_is_rejected(tmp_path, sample):
    sample["card_fee"]["amount"] = "one hundred twenty"
    assert_rejected(tmp_path, sample, "card_fee.amount")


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
        ("card_fee", "amount", 2001),
        ("card_fee", "additional_card", -5),
    ],
)
def test_rule5_out_of_range_fee_or_rate_is_rejected(tmp_path, sample, section, field, bad_value):
    sample[section][field] = bad_value
    assert_rejected(tmp_path, sample, field)


def test_rule5_limits_themselves_are_allowed(tmp_path, sample):
    sample["fees"]["fx_fee_percent"] = 5
    sample["fees"]["purchase_apr"] = 40
    sample["card_fee"]["amount"] = 2000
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
    card["signup_bonuses"][0]["unit"] = "points"
    assert_rejected(tmp_path, card, "signup_bonuses")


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


# --- Rule 11: card fee period and waivers ---------------------------------------------------


def monthly_fee_version(card: dict) -> dict:
    """$20 a month, waived in full for clients who meet an asset condition."""
    card = copy.deepcopy(card)
    card["card_fee"] = {
        "amount": 20,
        "period": "monthly",
        "additional_card": 0,
        "first_year_waived": False,
        "waivers": [
            {
                "id": "assets",
                "condition": "At least $100,000 in assets with the bank",
                "waived_amount": 20,
            },
            {
                "id": "pay_deposit",
                "condition": "Pay of $4,000 or more deposited each month",
                "waived_amount": 20,
            },
        ],
    }
    return card


def test_rule11_monthly_fee_with_waivers_loads(tmp_path, sample):
    card = load_card(write_card(tmp_path, monthly_fee_version(sample)), today=TODAY)
    assert card.card_fee.period == "monthly"
    assert [w.id for w in card.card_fee.waivers] == ["assets", "pay_deposit"]


def test_rule11_unknown_fee_period_is_rejected(tmp_path, sample):
    sample["card_fee"]["period"] = "weekly"
    assert_rejected(tmp_path, sample, "period")


def test_rule11_monthly_fee_above_2000_a_year_is_rejected(tmp_path, sample):
    card = monthly_fee_version(sample)
    card["card_fee"]["amount"] = 167  # 167 × 12 = 2,004
    card["card_fee"]["waivers"] = []
    assert_rejected(tmp_path, card, "2000")


def test_rule11_waiver_larger_than_fee_is_rejected(tmp_path, sample):
    card = monthly_fee_version(sample)
    card["card_fee"]["waivers"][0]["waived_amount"] = 25
    assert_rejected(tmp_path, card, "waived_amount")


def test_rule11_duplicate_waiver_ids_are_rejected(tmp_path, sample):
    card = monthly_fee_version(sample)
    card["card_fee"]["waivers"][1]["id"] = "assets"
    assert_rejected(tmp_path, card, "waiver id")


# --- Rule 12: sign-up bonus parts -----------------------------------------------------------


def test_rule12_multi_part_bonus_loads(tmp_path, sample):
    """Like a 15,000-point first-purchase bonus plus 30,000 after $3,000 in 4 months."""
    sample["signup_bonuses"] = [
        {
            "amount": 15000,
            "unit": "points",
            "min_spend": 0,
            "window_months": 3,
            "frequency": "once",
            "offer_ends": None,
        },
        {
            "amount": 30000,
            "unit": "points",
            "min_spend": 3000,
            "window_months": 4,
            "frequency": "once",
            "offer_ends": "2027-03-01",
        },
    ]
    card = load_card(write_card(tmp_path, sample), today=TODAY)
    assert [b.amount for b in card.signup_bonuses] == [15000, 30000]


def test_rule12_monthly_bonus_loads(tmp_path, sample):
    """Like 2,500 points in each of the first 12 months with $1,000 of spending."""
    sample["signup_bonuses"] = [
        {
            "amount": 2500,
            "unit": "points",
            "min_spend": 1000,
            "window_months": 12,
            "frequency": "each_month",
            "offer_ends": None,
        },
    ]
    card = load_card(write_card(tmp_path, sample), today=TODAY)
    assert card.signup_bonuses[0].frequency == "each_month"


def test_rule12_unknown_bonus_frequency_is_rejected(tmp_path, sample):
    sample["signup_bonuses"][0]["frequency"] = "yearly"
    assert_rejected(tmp_path, sample, "frequency")


def test_rule12_zero_bonus_amount_is_rejected(tmp_path, sample):
    sample["signup_bonuses"][0]["amount"] = 0
    assert_rejected(tmp_path, sample, "amount")


# --- Rule 13: introductory rates ------------------------------------------------------------


def intro_rate_version(card: dict) -> dict:
    """A cash-back card with 5 % on all purchases for the first 5 weeks."""
    card = cash_back_version(card)
    card["intro_rates"] = [
        {
            "categories": "all",
            "rate": 5,
            "rate_unit": "percent",
            "stacking": "replaces",
            "duration": {"value": 5, "unit": "weeks"},
            "spend_cap": None,
            "offer_ends": None,
        },
    ]
    return card


def test_rule13_intro_rate_on_all_purchases_loads(tmp_path, sample):
    card = load_card(write_card(tmp_path, intro_rate_version(sample)), today=TODAY)
    assert card.intro_rates[0].categories == "all"
    assert card.intro_rates[0].duration.unit == "weeks"


def test_rule13_intro_rate_on_listed_categories_with_cap_loads(tmp_path, sample):
    card = intro_rate_version(sample)
    card["intro_rates"][0].update(
        {
            "categories": ["grocery", "dining"],
            "rate": 10,
            "spend_cap": 2000,
            "duration": {"value": 3, "unit": "months"},
        }
    )
    loaded = load_card(write_card(tmp_path, card), today=TODAY)
    assert loaded.intro_rates[0].categories == ["grocery", "dining"]


def test_rule13_intro_rate_unit_must_match_reward_type(tmp_path, sample):
    card = intro_rate_version(sample)
    card["intro_rates"][0]["rate_unit"] = "points_per_dollar"
    assert_rejected(tmp_path, card, "rate_unit")


def test_rule13_intro_rate_may_exceed_the_normal_limit(tmp_path, sample):
    """Real offers go above the 10 % normal limit, e.g. "15 % extra on your first $2,000"."""
    card = intro_rate_version(sample)
    card["intro_rates"][0].update({"rate": 15, "stacking": "adds", "spend_cap": 2000})
    loaded = load_card(write_card(tmp_path, card), today=TODAY)
    assert loaded.intro_rates[0].rate == 15


def test_rule13_intro_rate_above_its_own_limit_is_rejected(tmp_path, sample):
    card = intro_rate_version(sample)
    card["intro_rates"][0]["rate"] = 21
    assert_rejected(tmp_path, card, "limit")


@pytest.mark.parametrize("categories", [[], ["grocery", "grocery"]])
def test_rule13_empty_or_repeated_intro_categories_are_rejected(tmp_path, sample, categories):
    card = intro_rate_version(sample)
    card["intro_rates"][0]["categories"] = categories
    assert_rejected(tmp_path, card, "categories")


def test_rule13_zero_intro_duration_is_rejected(tmp_path, sample):
    card = intro_rate_version(sample)
    card["intro_rates"][0]["duration"]["value"] = 0
    assert_rejected(tmp_path, card, "duration")


def test_rule13_intro_rate_added_on_top_of_base_rate_loads(tmp_path, sample):
    """Some offers pay extra on top of the normal rate, e.g. "5 % extra on your first $2,000"."""
    card = intro_rate_version(sample)
    card["intro_rates"][0].update({"stacking": "adds", "spend_cap": 2000})
    loaded = load_card(write_card(tmp_path, card), today=TODAY)
    assert loaded.intro_rates[0].stacking == "adds"


@pytest.mark.parametrize("stacking", ["on_top", None])
def test_rule13_unknown_or_missing_intro_stacking_is_rejected(tmp_path, sample, stacking):
    card = intro_rate_version(sample)
    card["intro_rates"][0]["stacking"] = stacking
    assert_rejected(tmp_path, card, "stacking")


# --- Rule 14: caps shared by several categories ---------------------------------------------


def shared_cap_version(card: dict) -> dict:
    """Grocery and dining share one $25,000-a-year cap at their higher rates."""
    card = copy.deepcopy(card)
    card["earn_rules"][0]["cap"] = None
    card["earn_rules"][0]["rate_after_cap"] = None
    card["shared_caps"] = [
        {
            "categories": ["grocery", "dining"],
            "amount": 25000,
            "period": "annual",
            "rate_after_cap": 1,
        },
    ]
    return card


def test_rule14_shared_cap_loads(tmp_path, sample):
    card = load_card(write_card(tmp_path, shared_cap_version(sample)), today=TODAY)
    assert card.shared_caps[0].categories == ["grocery", "dining"]


def test_rule14_shared_cap_category_needs_an_earn_rule(tmp_path, sample):
    card = shared_cap_version(sample)
    card["shared_caps"][0]["categories"] = ["grocery", "gas"]
    assert_rejected(tmp_path, card, "gas")


def test_rule14_category_with_its_own_cap_cannot_share_a_cap(tmp_path, sample):
    card = shared_cap_version(sample)
    card["earn_rules"][0]["cap"] = {"amount": 1000, "period": "monthly"}
    card["earn_rules"][0]["rate_after_cap"] = 1
    assert_rejected(tmp_path, card, "own cap")


def test_rule14_category_in_two_shared_caps_is_rejected(tmp_path, sample):
    card = shared_cap_version(sample)
    card["shared_caps"].append(
        {
            "categories": ["dining", "everything_else"],
            "amount": 5000,
            "period": "annual",
            "rate_after_cap": 1,
        }
    )
    assert_rejected(tmp_path, card, "more than one shared cap")


def test_rule14_shared_cap_needs_two_categories(tmp_path, sample):
    card = shared_cap_version(sample)
    card["shared_caps"][0]["categories"] = ["grocery"]
    assert_rejected(tmp_path, card, "categories")


def test_rule14_shared_cap_rate_after_cap_is_range_checked(tmp_path, sample):
    card = shared_cap_version(sample)
    card["shared_caps"][0]["rate_after_cap"] = 21
    assert_rejected(tmp_path, card, "limit")


# --- Rule 15: categories the cardholder chooses ---------------------------------------------


def chosen_categories_version(card: dict) -> dict:
    """A cash-back card: 2 % on 2 categories the cardholder picks from a list."""
    card = cash_back_version(card)
    card["earn_rules"] = [r for r in card["earn_rules"] if r["category"] == "everything_else"]
    card["earn_rules"][0]["rate"] = 0.5
    card["chosen_categories"] = [
        {
            "choose": 2,
            "options": ["grocery", "dining", "gas", "recurring_bills"],
            "rate": 2,
            "rate_unit": "percent",
            "cap": None,
            "rate_after_cap": None,
        },
    ]
    return card


def test_rule15_chosen_categories_load(tmp_path, sample):
    card = load_card(write_card(tmp_path, chosen_categories_version(sample)), today=TODAY)
    assert card.chosen_categories[0].choose == 2


def test_rule15_choose_more_than_the_options_is_rejected(tmp_path, sample):
    card = chosen_categories_version(sample)
    card["chosen_categories"][0]["choose"] = 5
    assert_rejected(tmp_path, card, "choose")


def test_rule15_choose_zero_is_rejected(tmp_path, sample):
    card = chosen_categories_version(sample)
    card["chosen_categories"][0]["choose"] = 0
    assert_rejected(tmp_path, card, "choose")


def test_rule15_everything_else_cannot_be_an_option(tmp_path, sample):
    card = chosen_categories_version(sample)
    card["chosen_categories"][0]["options"].append("everything_else")
    assert_rejected(tmp_path, card, "everything_else")


def test_rule15_option_with_a_fixed_earn_rule_is_rejected(tmp_path, sample):
    card = chosen_categories_version(sample)
    card["earn_rules"].append(
        {"category": "gas", "rate": 1, "rate_unit": "percent", "cap": None, "rate_after_cap": None}
    )
    assert_rejected(tmp_path, card, "gas")


def test_rule15_chosen_rate_unit_must_match_reward_type(tmp_path, sample):
    card = chosen_categories_version(sample)
    card["chosen_categories"][0]["rate_unit"] = "points_per_dollar"
    assert_rejected(tmp_path, card, "rate_unit")


# --- Freshness (last-verified policy) -----------------------------------------------------


@pytest.mark.parametrize(
    ("days_old", "expected"),
    [(0, "current"), (90, "current"), (91, "aging"), (180, "aging"), (181, "stale")],
)
def test_freshness_boundaries(days_old, expected):
    card = load_card(FIXTURES / f"{SAMPLE_ID}.json", today=TODAY)  # verified 2026-12-01
    today = date.fromordinal(card.last_verified.toordinal() + days_old)
    assert freshness(card, today) == expected


# --- Real card data ---------------------------------------------------------------------------

REAL_CARDS = Path(__file__).parent.parent / "data" / "cards"


def test_real_card_files_all_load():
    """Every file in data/cards passes every rule, so a bad edit fails CI.

    Freshness is not checked here: it depends on today's date, and the app reports it instead.
    """
    cards = load_all_cards(REAL_CARDS, today=date.today())
    assert len(cards) == 5
