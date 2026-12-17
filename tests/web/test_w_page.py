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
