"""Phase 7 Task 5: the web page in a real (headless) browser, with a fake Claude."""

import time

import pytest
from conftest import browser_missing
from e_helpers import AVION, AutoModel
from playwright.sync_api import expect
from w_helpers import FakeGitHub

from ccva.web.settings import Settings


class _SlowStream:
    def __init__(self, inner, delay: float):
        self._inner, self._delay = inner, delay

    def __enter__(self):
        self._inner.__enter__()
        return self

    def __exit__(self, *exc):
        return self._inner.__exit__(*exc)

    @property
    def text_stream(self):
        for piece in self._inner.text_stream:
            for word in piece.split(" "):
                time.sleep(self._delay)
                yield word + " "

    def get_final_message(self):
        return self._inner.get_final_message()


class SlowModel(AutoModel):
    """Streams each reply slowly, so Start over can happen in the middle of one."""

    delay = 0.15  # seconds per word

    def _stream(self, **kwargs):
        return _SlowStream(super()._stream(**kwargs), self.delay)


class SlowAfterAnswerModel(AutoModel):
    """Fast first reply; every reply after an answer is very slow (about 15 seconds).

    So a new check's first reply arrives within seconds, while the old check's reply is still
    streaming when Start over is pressed: the race the Phase 6 fix is about, made certain.
    """

    def _stream(self, **kwargs):
        stream = super()._stream(**kwargs)
        answered = len(self._results(kwargs["messages"])) > 1
        return _SlowStream(stream, 0.5) if answered else stream


def start_with_keyboard(page):
    expect(page.locator(f'input[value="{AVION}"]')).to_be_visible()
    page.locator(f'input[value="{AVION}"]').focus()
    page.keyboard.press("Space")
    expect(page.locator(f'input[value="{AVION}"]')).to_be_checked()
    page.keyboard.press("Tab")
    while page.evaluate("document.activeElement.id") != "start-button":
        page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page.locator("#chat-section")).to_be_visible()


def send(page, text):
    page.locator("#message").fill(text)
    page.keyboard.press("Enter")


def test_keyboard_only_start(page_at):
    page, _, errors = page_at(AutoModel(AVION, "light"))
    start_with_keyboard(page)
    expect(page.locator("#chat-log")).to_contain_text("Next:")
    expect(page.locator("#message")).to_be_enabled()
    assert errors == []


def test_streamed_reply_then_input_reenabled(page_at):
    page, _, _ = page_at(SlowModel(AVION, "light"))
    start_with_keyboard(page)
    expect(page.locator("#chat-log")).to_contain_text("Next:", timeout=15000)
    expect(page.locator("#message")).to_be_enabled()
    expect(page.locator("#send-button")).to_be_enabled()


def test_result_section_has_table_headers(page_at):
    page, _, errors = page_at(AutoModel(AVION, "light"))
    start_with_keyboard(page)
    for _ in range(10):
        if page.locator("#result-section").is_visible():
            break
        expect(page.locator("#message")).to_be_enabled(timeout=10000)
        time.sleep(2.1)  # the app allows one message every 2 seconds
        send(page, "my answer")
    expect(page.locator("#result-section")).to_be_visible(timeout=10000)
    headers = page.locator('#result-section th[scope="col"]').all_inner_texts()
    assert "Year 1" in headers and "Year 2 and later" in headers
    assert page.locator('#result-section th[scope="row"]').count() >= 2
    assert errors == []


def test_start_over_mid_reply_is_clean(page_at):
    page, _, _ = page_at(SlowAfterAnswerModel(AVION, "light"))
    page.on("dialog", lambda d: d.accept())  # "Start a new check?"
    start_with_keyboard(page)
    expect(page.locator("#chat-log")).to_contain_text("Next:")
    expect(page.locator("#send-button")).to_be_enabled()
    time.sleep(2.1)  # the app allows one message every 2 seconds
    send(page, "my answer")
    expect(page.locator("#send-button")).to_be_disabled()
    time.sleep(2.0)  # the slow second reply is streaming now
    page.locator("#start-over").click()
    expect(page.locator("#cards-section")).to_be_visible()
    start_with_keyboard(page)
    expect(page.locator("#chat-log")).to_contain_text("Next:", timeout=8000)
    time.sleep(1.5)  # long enough for any leftover words from the old reply to arrive
    log = page.locator("#chat-log").inner_text()
    assert log.count("Next:") == 1, log
    expect(page.locator("#message")).to_be_enabled()


def test_focus_ring_visible_on_every_control(page_at):
    page, _, _ = page_at(AutoModel(AVION, "light"))
    expect(page.locator(f'input[value="{AVION}"]')).to_be_visible()
    seen = set()
    for _ in range(30):
        page.keyboard.press("Tab")
        info = page.evaluate(
            """() => {
                const e = document.activeElement;
                const s = getComputedStyle(e);
                return [e.tagName + '#' + (e.id || e.value), s.outlineStyle, s.outlineWidth];
            }"""
        )
        if info[0].startswith("BODY"):
            continue
        seen.add(info[0])
        assert info[1] != "none" and info[2] != "0px", info
    assert any("start-button" in s for s in seen)


def test_skip_becomes_failure_when_required(monkeypatch):
    monkeypatch.setenv("CCVA_REQUIRE_BROWSER", "1")
    with pytest.raises(pytest.fail.Exception):
        browser_missing("test")
    monkeypatch.setenv("CCVA_REQUIRE_BROWSER", "0")
    with pytest.raises(pytest.skip.Exception):
        browser_missing("test")


def finish_interview(page):
    for _ in range(20):
        if page.locator("#result-section").is_visible():
            break
        expect(page.locator("#message")).to_be_enabled(timeout=10000)
        time.sleep(2.1)  # the app allows one message every 2 seconds
        send(page, "my answer")
    expect(page.locator("#result-section")).to_be_visible(timeout=10000)


def test_piggy_bank_intro_comes_first(page_at):
    from ccva.agent import INTRO

    page, _, errors = page_at(AutoModel(AVION, "light"))
    expect(page).to_have_title("Piggy Bank")
    start_with_keyboard(page)
    first = page.locator("#chat-log .bubble").first
    expect(first).to_contain_text(INTRO)
    expect(first.locator(".who")).to_have_text("Piggy Bank")
    expect(page.locator("#chat-log .bubble.agent .who").nth(1)).to_have_text("Piggy Bank")
    assert errors == []


def test_result_starts_with_the_summary_card(page_at):
    page, _, errors = page_at(AutoModel(AVION, "light"))
    start_with_keyboard(page)
    finish_interview(page)
    card = page.locator("#result-section .summary-card")
    expect(card.locator("h3")).to_have_text("Why it isn't worth it for you")
    expect(card).to_contain_text("Card fee")
    expect(card).to_contain_text("−$120")
    expect(card).to_contain_text("You break even")
    expect(card).to_contain_text("120 − 120 = 0")
    expect(card).to_contain_text("Worth it in year 1 for the $550 welcome bonus")
    # the card comes before the table
    order = page.evaluate(
        "() => { const s = document.querySelector('#result-section .summary-card');"
        " const t = document.querySelector('#result-section table');"
        " return Boolean(s.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING); }"
    )
    assert order
    # every table row with a working shows it under its label
    expect(page.locator("#result-section tbody .working").first).to_contain_text("× 12 ×")
    assert errors == []


def test_summary_shows_estimate_note(page_at):
    # "not sure" twice to travel: the rewards line says it includes a typical value
    page, _, errors = page_at(AutoModel(AVION, "light", wrong={"spend:travel": "unknown"}))
    start_with_keyboard(page)
    finish_interview(page)
    card = page.locator("#result-section .summary-card")
    expect(card).to_contain_text("(includes a typical value you weren't sure about)")
    assert errors == []


READY = Settings(
    api_key_present=True, card_requests_repo="owner/requests", card_requests_token_present=True
)


def test_request_a_card_with_the_keyboard(page_at):
    fake = FakeGitHub()
    page, _, errors = page_at(AutoModel(AVION, "light"), settings=READY, github=fake)
    summary = page.locator("#request-box summary")
    expect(summary).to_be_visible()
    summary.focus()
    page.keyboard.press("Enter")
    page.locator("#request-bank").select_option("Other")
    expect(page.locator("#request-bank-other")).to_be_visible()
    page.locator("#request-bank-other").fill("Koho")
    page.locator("#request-card").fill("Prepaid Mastercard")
    page.locator("#request-card").press("Enter")
    thanks = page.locator("#request-thanks")
    expect(thanks).to_have_text(
        "Thanks! New cards are usually added within a week. Check back then."
    )
    expect(thanks).to_be_focused()
    assert fake.issues[0]["title"] == "Koho: Prepaid Mastercard"
    assert errors == []


def test_request_error_shows_server_words(page_at):
    page, _, _ = page_at(AutoModel(AVION, "light"))  # not configured
    page.locator("#request-box summary").click()
    page.locator("#request-bank").select_option("TD")
    page.locator("#request-card").fill("Aeroplan")
    page.locator("#request-card").press("Enter")
    expect(page.locator("#request-error")).to_have_text("Card requests aren't available right now.")


def test_request_form_hidden_when_banks_fail(page_at):  # Review Focus 5
    page, base, _ = page_at(AutoModel(AVION, "light"))
    page.route("**/api/banks", lambda route: route.abort())
    page.goto(base + "/")
    expect(page.locator(f'input[value="{AVION}"]')).to_be_visible()
    expect(page.locator("#request-box")).to_have_count(1)  # on the page, just not shown
    expect(page.locator("#request-box")).to_be_hidden()
