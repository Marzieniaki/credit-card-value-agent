"""Task 1: the yardstick (code-computed expected results) against the Phase 2 hand checks.

Mid column of tests/hand_checks/<card>.md, (year 1, year 2+), by breakdown line key. A line is
compared only when every answer it depends on was asked in the interview (spec: "Hand
cross-check"); lines built on an assumed answer may differ from the hand check by design.
"""

from datetime import date

import pytest

from ccva.agent.lines import line_drivers
from ccva.agent.result import build_result
from ccva.eval.expected import expected_session

HAND_DATE = date(2026, 12, 11)

HAND_LINES = {
    ("cibc_aventura_visa_infinite", "light"): {
        "grocery": ("54.00", "54.00"),
        "gas": ("18.00", "18.00"),
        "drugstore": ("0.00", "0.00"),
        "everything_else": ("72.00", "72.00"),
        "bonus:0": ("150.00", "0.00"),
        "bonus:1": ("200.00", "0.00"),
        "card_fee": ("0.00", "-139.00"),
    },
    ("cibc_aventura_visa_infinite", "heavy"): {
        "grocery": ("216.00", "216.00"),
        "gas": ("54.00", "54.00"),
        "drugstore": ("18.00", "18.00"),
        "everything_else": ("390.00", "390.00"),
        "bonus:0": ("150.00", "0.00"),
        "bonus:1": ("200.00", "0.00"),
        "card_fee": ("0.00", "-139.00"),
        "fx_fee": ("-90.00", "-90.00"),
    },
    ("rbc_avion_visa_infinite", "light"): {
        "travel": ("0.00", "0.00"),
        "everything_else": ("120.00", "120.00"),
        "bonus:0": ("350.00", "0.00"),
        "bonus:1": ("200.00", "0.00"),
        "card_fee": ("-120.00", "-120.00"),
    },
    ("rbc_avion_visa_infinite", "heavy"): {
        "travel": ("60.00", "60.00"),
        "everything_else": ("534.00", "534.00"),
        "bonus:0": ("350.00", "0.00"),
        "bonus:1": ("200.00", "0.00"),
        "card_fee": ("-120.00", "-120.00"),
        "fx_fee": ("-90.00", "-90.00"),
    },
    ("rbc_cash_back_mastercard", "light"): {
        "grocery": ("72.00", "72.00"),
        "gas": ("12.00", "12.00"),
        "transit": ("0.00", "0.00"),
        "everything_else": ("36.00", "36.00"),
        "intro:0": ("100.00", "0.00"),
        "card_fee": ("0.00", "0.00"),
    },
    ("rbc_cash_back_mastercard", "heavy"): {
        "grocery": ("288.00", "288.00"),
        "gas": ("36.00", "36.00"),
        "transit": ("12.00", "12.00"),
        "everything_else": ("195.00", "195.00"),
        "intro:0": ("100.00", "0.00"),
        "card_fee": ("0.00", "0.00"),
        "fx_fee": ("-90.00", "-90.00"),
    },
    ("rbc_cash_back_preferred_world_elite_mastercard", "light"): {
        "grocery": ("108.00", "108.00"),
        "dining": ("36.00", "36.00"),
        "gas": ("36.00", "36.00"),
        "transit": ("0.00", "0.00"),
        "streaming": ("7.20", "7.20"),
        "everything_else": ("57.60", "57.60"),
        "intro:0": ("300.00", "0.00"),
        "card_fee": ("-120.00", "-120.00"),
    },
    ("rbc_cash_back_preferred_world_elite_mastercard", "heavy"): {
        "grocery": ("432.00", "432.00"),
        "dining": ("180.00", "180.00"),
        "gas": ("108.00", "108.00"),
        "transit": ("36.00", "36.00"),
        "streaming": ("18.00", "18.00"),
        "everything_else": ("324.00", "324.00"),
        "intro:0": ("300.00", "0.00"),
        "card_fee": ("-120.00", "-120.00"),
        "fx_fee": ("-90.00", "-90.00"),
    },
    ("wealthsimple_visa_infinite_plus", "light"): {
        "foreign_currency": ("0.00", "0.00"),
        "everything_else": ("240.00", "240.00"),
        "intro:0": ("34.62", "0.00"),
        "card_fee": ("-240.00", "-240.00"),
    },
    ("wealthsimple_visa_infinite_plus", "heavy"): {
        "foreign_currency": ("0.00", "0.00"),
        "everything_else": ("1092.00", "1092.00"),
        "intro:0": ("157.50", "0.00"),
        "card_fee": ("-240.00", "-240.00"),
    },
}


@pytest.mark.parametrize(("card_id", "persona"), sorted(HAND_LINES))
def test_yardstick_matches_hand_on_asked_lines(card_id, persona):
    s = expected_session(card_id, persona, HAND_DATE)
    asked = set(s.answers.known) | set(s.answers.dont_know)
    lines = {line["key"]: line for line in build_result(s)["breakdown"]["lines"]}
    compared = 0
    for key, (y1, y2) in HAND_LINES[(card_id, persona)].items():
        needs = line_drivers(s.card, s.model, key)
        if needs is None or not needs <= asked:
            continue
        assert (lines[key]["year1"]["mid"], lines[key]["year2_plus"]["mid"]) == (y1, y2), key
        compared += 1
    assert compared >= 1  # the check must compare something on every card
