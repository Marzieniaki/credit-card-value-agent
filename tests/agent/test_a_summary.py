"""Piggy Bank: the short "why" summary, built by code from the result table."""

from datetime import date
from decimal import Decimal

from a_helpers import answered_session

from ccva.agent.result import build_result
from ccva.agent.session import Session
from ccva.agent.summary import SummaryFacts, build_summary
from ccva.eval.expected import expected_result, load_data
from ccva.eval.personas import RUNS

TODAY = date(2026, 12, 18)
AVION = "rbc_avion_visa_infinite"


def summary_for(card_id: str, persona: str) -> dict:
    return expected_result(card_id, persona, TODAY)["summary"]


def pairs(s: dict) -> list[tuple[str, str]]:
    return [(line["label"], line["amount"]) for line in s["lines"]]


def test_avion_light_breaks_even():
    # checked 2026-12-18: year 2 is rewards $120 and the $120 fee; year 1 adds $550 of bonus
    s = summary_for(AVION, "light")
    assert s["title"] == "Why it isn't worth it for you"
    assert pairs(s) == [("Card fee", "-120.00"), ("Rewards on your spending", "120.00")]
    assert [line["amount_text"] for line in s["lines"]] == ["−$120", "+$120"]
    assert s["total"] == "0.00" and s["total_text"] == "$0"
    assert s["total_label"] == "You break even"
    assert s["sum_text"] == "120 − 120 = 0"
    assert s["year1_note"] == "Worth it in year 1 for the $550 welcome bonus, then it breaks even."


def test_rewards_line_working_for_points():
    rewards = summary_for(AVION, "light")["lines"][1]
    assert rewards["working"] == (
        "on $1,000 a month in 1 category, with points valued at about 1¢ each "
        "(worked out in the table below)"
    )


def test_rewards_line_working_for_cash_back():
    s = summary_for("rbc_cash_back_mastercard", "light")
    rewards = next(line for line in s["lines"] if line["label"] == "Rewards on your spending")
    assert "categories (each one in the table below)" in rewards["working"]
    assert "points" not in rewards["working"]


def test_worth_it_comes_out_ahead():
    s = summary_for("cibc_aventura_visa_infinite", "heavy")
    assert s["title"] == "Why it's worth it for you"
    assert s["total_label"] == "You come out ahead"
    assert s["year1_note"].startswith("In year 1 you also get the $")


def test_a_loss_says_how_much():
    s = summary_for(AVION, "balance")  # year 2: −$35.80
    assert s["title"] == "Why it isn't worth it for you"
    # the label carries the sign: "You'd lose $35.80", never "You'd lose −$35.80"
    assert s["total_label"] == "You'd lose" and s["total_text"] == "$35.80"
    assert s["total"] == "-35.80"
    assert s["sum_text"].endswith("= −35.80")
    labels = [line["label"] for line in s["lines"]]
    assert "Interest on your balance" in labels and "Foreign transaction fees" in labels


def test_every_persona_adds_up():
    for card_id, persona in RUNS:
        result = expected_result(card_id, persona, TODAY)
        s = result["summary"]
        amounts = [Decimal(line["amount"]) for line in s["lines"]]
        assert sum(amounts) == Decimal(s["total"]), (card_id, persona)
        assert Decimal(s["total"]) == Decimal(result["breakdown"]["year2_plus"]["mid"])
        assert all(a != 0 for a in amounts), (card_id, persona)
        assert 1 <= len(s["lines"]) <= 6, (card_id, persona)


def test_a_single_line_has_no_written_sum():
    # RBC Cash Back light: no fee, no costs, so rewards are the whole story
    s = summary_for("rbc_cash_back_mastercard", "light")
    # transit is asked now (light spends $0 there), not filled in at a typical $100 a month
    assert pairs(s) == [("Rewards on your spending", "120.00")]
    assert s["sum_text"] == "" and s["total_label"] == "You come out ahead"


def _facts(depends_on=None):
    return SummaryFacts(monthly_spend=Decimal(1000), cents_per_point=None, depends_on=depends_on)


def test_title_for_paid_in_full():
    result = expected_result("rbc_cash_back_mastercard", "light", TODAY)
    result["verdict"] = "worth_it_if_paid_in_full"
    assert build_summary(result, _facts())["title"] == (
        "Worth it only if you pay in full each month"
    )


def test_title_for_depends_names_the_biggest_unknown():
    result = expected_result("rbc_cash_back_mastercard", "light", TODAY)
    result["verdict"] = "depends"
    s = build_summary(result, _facts("whether you carry a balance"))
    assert s["title"] == "It's close: it depends on whether you carry a balance"
    assert build_summary(result, _facts())["title"] == "It's close: it depends on your answers"


def test_depends_after_only_dont_knows_names_a_question():
    # Preferred: every answer "unknown" -> stops at 10 questions with "depends"
    from ccva.agent.result import build_result

    cards, models = load_data(TODAY)
    s = Session(
        today=TODAY,
        cards=cards,
        models=models,
        card_id="rbc_cash_back_preferred_world_elite_mastercard",
    )
    while not s.finished:
        s.record_answer(s.pending, "unknown")
    result = build_result(s)
    assert result["verdict"] == "depends"
    title = result["summary"]["title"]
    assert title.startswith("It's close: it depends on ") and "your answers" not in title


def test_summary_marks_estimates():
    rough = build_result(answered_session(AVION, {"spend:travel": ["unknown", "between"]}))
    line = next(x for x in rough["summary"]["lines"] if x["label"] == "Rewards on your spending")
    assert line["estimate"] == "rough"
    assert line["working"].endswith(" (includes a rough answer)")

    typical = build_result(answered_session(AVION, {"spend:travel": ["unknown", "unknown"]}))
    line = next(x for x in typical["summary"]["lines"] if x["label"] == "Rewards on your spending")
    assert line["estimate"] == "typical"
    assert line["working"].endswith(" (includes a typical value you weren't sure about)")

    exact = build_result(answered_session(AVION))
    assert all(x["estimate"] == "" for x in exact["summary"]["lines"])


def test_extra_cards_line_is_not_marked_by_other_estimates():
    # Review finding: an exact extra-card count was marked as a typical value because
    # everything-else spending was "not sure".
    for card_id in (
        "cibc_aventura_visa_infinite",
        "rbc_cash_back_preferred_world_elite_mastercard",
    ):
        unsure = {"additional_cards": 2, "spend:everything_else": ["unknown", "unknown"]}
        s = build_result(answered_session(card_id, unsure))["summary"]
        line = next(x for x in s["lines"] if x["label"] == "Extra cards")
        assert line["estimate"] == "", card_id
        assert "includes" not in line["working"], card_id
