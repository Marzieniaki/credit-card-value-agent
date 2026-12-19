"""Card requests: the bank list, text cleaning and input checks."""

from datetime import date

import pytest

from ccva.web.requests import (
    BANKS,
    OTHER,
    CardRequestBody,
    CardRequestError,
    CleanRequest,
    clean_text,
    comment_body,
    issue_body,
    parse_card_request,
)


def test_banks_list_is_the_spec_list():
    assert len(BANKS) == 19 and BANKS[-1] == OTHER == "Other"
    assert BANKS[0] == "American Express Canada" and "Wealthsimple" in BANKS


def test_mention_is_removed():
    assert clean_text("@octocat ION+") == "at octocat ION+"
    assert "@" not in clean_text("a@b@c")


def test_markdown_link_becomes_plain_words():
    assert clean_text("[x](https://evil)") == "xhttps://evil"


def test_html_loses_brackets():
    assert clean_text("<script>alert(1)</script>") == "scriptalert1/script"


def test_whitespace_and_control_characters():
    assert clean_text("  RBC \t\n  ION+  ") == "RBC ION+"
    assert clean_text("A\x00B\u200bC\u202eD") == "ABCD"  # control, zero-width, direction override


def test_real_names_survive():
    assert clean_text("Odyssée 2% $0 cash-back!") == "Odyssée 2% $0 cash-back!"


def test_every_listed_character_is_removed():
    assert clean_text("a<>[]()`*_#|~\\b") == "ab"


def test_card_of_only_symbols_is_empty():  # Review Focus 1
    for card in ("***", "<>", "   ", "`#`"):
        with pytest.raises(CardRequestError) as e:
            parse_card_request(CardRequestBody(bank="TD", card=card))
        assert e.value.key == "no_card"


def test_listed_bank_ignores_bank_other():
    req = parse_card_request(CardRequestBody(bank="TD", bank_other="junk", card=" Aeroplan "))
    assert req == CleanRequest(bank="TD", card="Aeroplan")
    assert req.title == "TD: Aeroplan"


def test_other_uses_the_cleaned_bank_name():
    req = parse_card_request(CardRequestBody(bank="Other", bank_other=" Koho @x ", card="Prepaid"))
    assert req.bank == "Koho at x"


@pytest.mark.parametrize(
    ("body", "key"),
    [
        ({"bank": "Bank of Nowhere", "card": "X"}, "unknown_bank"),
        ({"bank": "td", "card": "X"}, "unknown_bank"),  # the list is exact
        ({"bank": "Other", "card": "X"}, "no_bank_name"),
        ({"bank": "Other", "bank_other": "  ", "card": "X"}, "no_bank_name"),
        ({"bank": "Other", "bank_other": "B" * 61, "card": "X"}, "bank_too_long"),
        ({"bank": "TD", "card": ""}, "no_card"),
        ({"bank": "TD", "card": "C" * 81}, "card_too_long"),
    ],
)
def test_bad_input(body, key):
    with pytest.raises(CardRequestError) as e:
        parse_card_request(CardRequestBody(**body))
    assert e.value.key == key


def test_length_counts_after_trimming():
    req = parse_card_request(CardRequestBody(bank="TD", card="  " + "C" * 80 + "  "))
    assert len(req.card) == 80


def test_issue_body_keeps_visitor_text_in_a_code_block():
    body = issue_body(CleanRequest(bank="TD", card="www.example.com"), date(2026, 12, 18))
    assert body == (
        "Requested from the Piggy Bank site on 2026-12-18 (Toronto).\n\n"
        "```text\nBank: TD\nCard: www.example.com\n```\n"
    )


def test_comment_body():
    assert comment_body(date(2026, 12, 18)) == "+1: requested again on 2026-12-18."
