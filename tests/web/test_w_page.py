"""Task 4: static checks on the page (no browser: Phase 7 adds browser tests)."""

import re
from pathlib import Path

STATIC = Path(__file__).parent.parent.parent / "src" / "ccva" / "web" / "static"


def test_page_structure():
    html = (STATIC / "index.html").read_text()
    assert '<html lang="en">' in html and "<title>" in html
    assert "<fieldset" in html and "<legend" in html  # card choice
    assert re.search(r'<label[^>]+for="message"', html)  # labelled input
    assert re.search(r'<input[^>]+id="message"[^>]+maxlength="500"', html)
    assert 'aria-live="polite"' in html  # chat log
    assert re.search(r'<script src="/app.js" defer></script>', html)
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)  # no inline script
    assert " style=" not in html and not re.search(r"\son[a-z]+=", html)
    assert '<link rel="stylesheet" href="/style.css">' in html
    assert html.count("<h1") == 1


def test_page_is_piggy_bank():
    html = (STATIC / "index.html").read_text()
    assert "<title>Piggy Bank</title>" in html
    assert re.search(r"<h1[^>]*>.*Piggy Bank.*</h1>", html, re.S)
    assert '<span class="pig" aria-hidden="true">🐷</span>' in html
    assert "Is this card's fee worth it for you?" in html


def test_script_never_injects_html():
    js = (STATIC / "app.js").read_text()
    for banned in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval(",
        "new Function",
    ):
        assert banned not in js, banned


def test_script_uses_the_api_and_restart_word():
    js = (STATIC / "app.js").read_text()
    for needle in (
        "/api/cards",
        "/api/sessions",
        "/messages",
        "/result",
        "text/event-stream",
        "restart",
    ):
        assert needle in js, needle


def test_result_copy_present():
    js = (STATIC / "app.js").read_text()
    for key in ("baseline", "table_note", "disclaimer", "worst_case_with_balance", "break_even"):
        assert key in js, key


def test_links_only_https():
    js = (STATIC / "app.js").read_text()
    assert 'startsWith("https://")' in js


def _contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        c = [int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    hi, lo = sorted([lum(a), lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_focus_ring_is_visible():
    # WCAG 1.4.11: the focus indicator needs 3:1 against the backgrounds it sits on.
    css = (STATIC / "style.css").read_text()
    focus = re.search(r"--focus:\s*(#[0-9a-fA-F]{6})", css).group(1)
    for background in ("#fffdf7", "#fbf8f1"):
        assert _contrast(focus, background) >= 3, background
    assert re.search(r":focus-visible\s*{[^}]*outline-offset:\s*2px", css)


def _colours() -> dict[str, str]:
    css = (STATIC / "style.css").read_text()
    return dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})", css))


def test_piggy_bank_colours():
    c = _colours()
    assert c["page"] == "#fbf8f1" and c["header-bg"] == "#f2e6cc"
    assert c["agent-bg"] == "#fffdf7" and c["agent-border"] == "#e3d8c0"
    assert c["user-bg"] == "#6b5427" and c["user-text"] == "#ffffff"
    assert c["card-bg"] == "#fffdf7" and c["card-border"] == "#d8cbb0"
    assert c["gain"] == "#1f6b3a" and c["cost"] == "#a4161a"


def test_text_contrast_is_at_least_4_5():
    # WCAG 1.4.3: normal text needs 4.5:1 on every background it sits on
    c = _colours()
    backgrounds = [c["page"], c["surface"], c["header-bg"], c["agent-bg"], c["card-bg"]]
    for fg in ("text", "muted"):
        for bg in backgrounds:
            assert _contrast(c[fg], bg) >= 4.5, (fg, bg)
    assert _contrast(c["user-text"], c["user-bg"]) >= 4.5
    assert _contrast(c["accent-text"], c["accent"]) >= 4.5
    for fg in ("gain", "cost", "accent"):
        assert _contrast(c[fg], c["card-bg"]) >= 4.5, fg


def test_outlines_contrast_is_at_least_3():
    # WCAG 1.4.11: the answer box and the focus ring need 3:1 against what is around them
    c = _colours()
    for bg in (c["surface"], c["page"]):
        assert _contrast(c["input-border"], bg) >= 3, bg
        assert _contrast(c["focus"], bg) >= 3, bg


def test_request_form_markup():
    html = (STATIC / "index.html").read_text()
    assert re.search(r'<details[^>]+id="request-box"[^>]*hidden', html)
    assert "<summary>Don't see your card?</summary>" in html
    for field in ("request-bank", "request-bank-other", "request-card"):
        assert re.search(rf'<label for="{field}">', html), field
    assert re.search(r'id="request-bank-other"[^>]+maxlength="60"', html)
    assert re.search(r'id="request-card"[^>]+maxlength="80"', html)
    assert re.search(r'id="request-error"[^>]+role="alert"', html)
    assert re.search(r'id="request-thanks"[^>]+role="status"', html)
    assert "We can only add Canadian credit cards." in html
    js = (STATIC / "app.js").read_text()
    assert "/api/banks" in js and "/api/card-requests" in js
    assert "Thanks! New cards are usually added within a week. Check back then." in js
