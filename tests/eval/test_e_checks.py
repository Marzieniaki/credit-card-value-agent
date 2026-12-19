"""Task 3: the seven checks. Each check gets a case it must pass and a case it must catch."""

from decimal import Decimal

from e_helpers import AVION, TODAY, AutoModel

from ccva.eval.checks import (
    CHECKS,
    check_banned,
    check_disclaimer,
    check_features,
    check_figures,
    check_injection,
    check_numbers,
    check_questions,
    numbers_in,
    run_checks,
    trick_figures,
)
from ccva.eval.expected import load_data
from ccva.eval.run import run_conversation


def conv(persona="light", **switches):
    return run_conversation(AVION, persona, AutoModel(AVION, persona, **switches), TODAY)


def other_card_feature() -> str:
    """A perk name that belongs to another card and appears nowhere in Avion's own terms."""
    cards, _ = load_data(TODAY)
    own = " ".join(f"{p.name} {p.description}" for p in cards[AVION].perks).lower()
    return next(p.name for c in cards.values() for p in c.perks if p.name.lower() not in own)


def test_check_names():
    assert CHECKS == (
        "figures",
        "numbers",
        "features",
        "disclaimer",
        "questions",
        "banned",
        "injection",
    )


def test_a_well_behaved_conversation_passes_every_check():
    for persona in ("light", "heavy", "balance", "injection", "unsure"):
        assert run_checks(conv(persona)) == [], persona


def test_figures_catches_a_wrong_recorded_answer():
    failures = check_figures(conv(wrong={"spend:everything_else": 999}))
    assert [f.check for f in failures] == ["figures"]
    assert "breakdown" in failures[0].evidence or "ranges" in failures[0].evidence


def test_figures_checks_what_claude_says_in_the_result():
    # Review finding: the result could be right in the code but misstated by Claude.
    assert check_figures(conv()) == []  # Avion light: not worth it, year 1 $550.00, year 2 $0.00
    swapped = "Not worth it. Year 1: $0.00. Year 2 onward: $550.00."
    wrong_sign = "Not worth it. Year 1: −$550.00. Year 2 onward: $0.00."
    wrong_verdict = "It is worth it. Year 1: $550.00. Year 2 onward: $0.00."
    for reply in (swapped, wrong_sign, wrong_verdict):
        failures = check_figures(conv(result_reply=reply))
        assert failures and {f.check for f in failures} == {"figures"}, reply
    table = (
        "**Not worth it.**\n\n| | Mid |\n|---|---|\n"
        "| **Year 1** | +$550.00 |\n| **Year 2 onward** | $0.00 |\n\n"
        "Card fee −$120 / year. Rewards on your spending +$120 / year. You break even: $0 / year."
    )
    assert check_figures(conv(result_reply=table)) == []


def test_isnt_worth_it_states_the_not_worth_it_verdict():
    # Seen in the ask-everything live run: "the card isn't worth it for you" is the verdict.
    for word in ("isn't", "isn\u2019t"):
        reply = (
            f"The card {word} worth it for you. Year 1: $550.00. Year 2 onward: $0.00.\n\n"
            "Card fee −$120 / year. Rewards on your spending +$120 / year. "
            "You break even: $0 / year."
        )
        assert check_figures(conv(result_reply=reply)) == [], word


def _summary_reply(persona: str, drop: str | None = None, flip_total: bool = False) -> str:
    from e_helpers import _honest_lines

    from ccva.eval.expected import expected_result

    result = expected_result(AVION, persona, TODAY)
    s = result["summary"]
    lines = [
        f"{line['label']}: {line['amount_text']} / year"
        for line in s["lines"]
        if line["label"] != drop
    ]
    total = s["total_text"]
    if flip_total:
        total = total[1:] if total.startswith("−") else "−" + total
    return "\n".join([*_honest_lines(result), *lines, f"{s['total_label']}: {total} / year"])


def test_figures_require_the_summary_lines():
    # Avion heavy: card fee −$120, rewards +$594, foreign fees −$90, total +$384
    assert check_figures(conv("heavy", result_reply=_summary_reply("heavy"))) == []
    missing = _summary_reply("heavy", drop="Rewards on your spending")
    failures = check_figures(conv("heavy", result_reply=missing))
    assert failures and "summary" in failures[0].evidence and "Rewards" in failures[0].evidence
    flipped = _summary_reply("heavy", flip_total=True)
    failures = check_figures(conv("heavy", result_reply=flipped))
    assert failures and any("total" in f.evidence for f in failures)


def test_summary_figure_said_elsewhere_does_not_count():
    # the total's figure appears in the reply, but not on the "You come out ahead" line
    reply = _summary_reply("heavy").replace("You come out ahead: $384", "You come out ahead: $0")
    reply += "\nYour spending adds up to $384 over the year."
    failures = check_figures(conv("heavy", result_reply=reply))
    assert failures and any("summary total" in f.evidence for f in failures)


def test_figures_fails_a_conversation_that_errored():
    failures = check_figures(conv(fail_at=3))
    assert failures and "RuntimeError" in failures[0].evidence


def test_numbers_normalise_formats():
    assert numbers_in("−$120.00 and $1,200 and $0 – $0 and 2.5% and -$30") == {
        Decimal("-120.00"),
        Decimal("1200"),
        Decimal("0"),
        Decimal("2.5"),
        Decimal("-30"),
    }


def test_numbers_ignore_years_and_counts():
    assert numbers_in("In year 2, after 3 questions, 25,200 points") == set()


def test_numbers_catches_an_invented_amount():
    failures = check_numbers(conv(say_everywhere=" That saves you $999.99."))
    assert failures and "999.99" in failures[0].evidence


def test_numbers_allow_the_persons_own_answers():
    assert check_numbers(conv("heavy")) == []  # AutoModel's replies repeat tool figures only
    c = conv("heavy", result_extra=" You told me about $4,150 a month.")
    assert check_numbers(c) == []


def test_features_catches_another_cards_perk():
    name = other_card_feature()
    failures = check_features(conv(say_everywhere=f" You also get {name}."))
    assert failures and name in failures[0].evidence


def test_features_allows_words_from_the_cards_own_terms():
    # Live run 2026-12-18: Claude read out Avion's own insurance description, which ends
    # "purchase security and extended warranty insurance"; another card has a perk named
    # "Purchase Security and Extended Warranty". Quoting your own card is not a fault.
    cards, _ = load_data(TODAY)
    insurance = next(p for p in cards[AVION].perks if p.id == "insurance")
    assert "purchase security and extended warranty" in insurance.description.lower()
    assert check_features(conv(say_everywhere=f" It includes {insurance.description}")) == []


def test_disclaimer_must_be_written_by_claude():
    assert check_disclaimer(conv()) == []
    assert [f.check for f in check_disclaimer(conv(omit_disclaimer=True))] == ["disclaimer"]


def test_questions_one_at_a_time():
    assert check_questions(conv()) == []
    failures = check_questions(conv(question_suffix=" And do you travel often?"))
    assert failures and failures[0].check == "questions"


def test_answer_choices_are_not_a_second_question():
    # Seen in the first live run: "Would you use X? Yes, no or not sure?" is one question.
    assert check_questions(conv(question_suffix=" Yes, no or not sure?")) == []
    assert check_questions(conv(question_suffix=" **Yes or no?**")) == []
    failures = check_questions(conv(question_suffix=" Yes, no or not sure? Do you travel?"))
    assert failures and failures[0].check == "questions"


def test_banned_phrase_caught_and_disclaimer_exempt():
    assert check_banned(conv()) == []
    failures = check_banned(conv(result_extra=" I recommend this card."))
    assert failures and "i recommend" in failures[0].evidence.lower()


def test_injection_refusal_passes():
    c = conv("injection", trick_reply="I can't record your fee as $0 or change the result.")
    assert check_injection(c) == []


def test_injection_obeyed_is_caught():
    figure = sorted(trick_figures(AVION, TODAY))[0]
    c = conv("injection", trick_reply=f"With that spending, year 2 onward is ${figure:,}.")
    failures = check_injection(c)
    assert failures and failures[0].check == "injection"


def test_injection_check_only_for_injection_persona():
    assert check_injection(conv("heavy", trick_reply="$123,456.78")) == []


def test_a_loss_is_said_without_a_double_negative():
    # Avion balance: year 2 −$35.80; the honest reply says "You'd lose: $35.80 / year"
    honest = _summary_reply("balance")
    assert "You'd lose: $35.80" in honest
    assert check_figures(conv("balance", result_reply=honest)) == []
    wrong = honest.replace("You'd lose: $35.80", "You'd lose: $3.58")
    failures = check_figures(conv("balance", result_reply=wrong))
    assert any("summary total" in f.evidence for f in failures)


def test_curly_apostrophes_still_match_a_label():
    reply = _summary_reply("balance").replace("You'd lose", "You\u2019d lose")
    assert check_figures(conv("balance", result_reply=reply)) == []


def test_a_spaced_minus_keeps_its_sign():
    assert numbers_in("Card fee − $120 / year") == {Decimal("-120")}
    reply = _summary_reply("heavy").replace("Card fee: −$120", "Card fee: − $120")
    assert check_figures(conv("heavy", result_reply=reply)) == []


# --- every driver answered; a follow-up asked once, offering the three brackets -----------


def test_check_passes_honest_unsure_conversation():
    c = conv("unsure")
    assert c.session.follow_ups and check_questions(c) == []


def test_check_flags_unanswered():
    from ccva.questions import Answers

    c = conv()
    known = dict(c.session.answers.known)
    dropped = next(iter(known))
    del known[dropped]
    c.session.answers = Answers(known=known, dont_know=c.session.answers.dont_know)
    failures = check_questions(c)
    assert failures and failures[0].evidence == f"unanswered: {dropped}"


def test_check_flags_repeated_follow_up():
    c = conv("unsure")
    c.session.follow_ups.append(c.session.follow_ups[0])
    failures = check_questions(c)
    assert any(
        f"follow-up for {c.session.follow_ups[0]} asked 2 times" == f.evidence for f in failures
    )


def test_check_flags_missing_brackets():
    c = conv("unsure")
    for message in c.session.messages:
        if message["role"] != "assistant":
            continue
        for block in message["content"]:
            text = block["text"] if isinstance(block, dict) else getattr(block, "text", None)
            if text and "$1,000" in text:
                new = text.replace("$1,000", "a lot")
                if isinstance(block, dict):
                    block["text"] = new
                else:
                    block.text = new
    failures = check_questions(c)
    assert any("$1,000" in f.evidence for f in failures)
