"""Task 4: known failures and the report."""

import json
from datetime import date

from e_helpers import AVION

from ccva.eval.checks import Failure
from ccva.eval.report import Row, compare, load_known, render

WS = "wealthsimple_visa_infinite_plus"


def test_load_known(tmp_path):
    path = tmp_path / "known.json"
    path.write_text(
        json.dumps(
            [
                {
                    "card_id": AVION,
                    "persona": "heavy",
                    "check": "banned",
                    "reason": "said 'I recommend' once",
                    "date": "2026-12-17",
                }
            ]
        )
    )
    assert load_known(path) == {(AVION, "heavy", "banned")}


def test_compare_reports_unexpected_and_fixed():
    found = {
        (AVION, "heavy"): [Failure("banned", "reply 3: says 'i recommend'")],
        (AVION, "light"): [],
        (WS, "light"): [],
    }
    known = {(AVION, "heavy", "banned"), (AVION, "light", "questions"), (WS, "heavy", "numbers")}
    problems = compare(found, known)
    # Avion heavy is listed: fine. Avion light's listed failure now passes: a problem.
    # WS heavy was not run: ignored.
    assert len(problems) == 1 and "now passes" in problems[0] and "light" in problems[0]
    problems = compare({(AVION, "light"): [Failure("numbers", "reply 2: 999.99")]}, set())
    assert len(problems) == 1 and "unexpected" in problems[0] and "999.99" in problems[0]


def test_report_lists_every_failure_with_evidence():
    rows = [
        Row(
            AVION,
            "heavy",
            [Failure("banned", "reply 3: says 'i recommend'")],
            3,
            {
                "input_tokens": 10,
                "output_tokens": 20,
                "cache_read_input_tokens": 0,
                "cache_creation_input_tokens": 0,
            },
        ),
        Row(
            AVION,
            "light",
            [],
            4,
            {
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_input_tokens": 0,
                "cache_creation_input_tokens": 0,
            },
        ),
    ]
    text = render(rows, "live", date(2026, 12, 17), known={(AVION, "heavy", "banned")})
    assert "2026-12-17" in text and "live" in text
    assert text.count("\n| ") >= 3  # header row + 2 rows
    assert "reply 3: says 'i recommend'" in text and "known failure" in text
