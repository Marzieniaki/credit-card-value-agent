"""Browser tests: the real app on a local port with a fake Claude, driven by headless Chromium.

The browser lives inside .venv (PLAYWRIGHT_BROWSERS_PATH=0). Without it these tests skip,
unless CCVA_REQUIRE_BROWSER=1 (set in CI), which turns the skip into a failure.
"""

import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"
sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))

INSTALL = "PLAYWRIGHT_BROWSERS_PATH=0 uv run playwright install chromium"


def browser_missing(reason: str) -> None:
    """Skip locally; fail in CI, where a skipped browser test would test nothing."""
    message = f"Chromium not available ({reason}). Install it with: {INSTALL}"
    if os.environ.get("CCVA_REQUIRE_BROWSER") == "1":
        pytest.fail(message)
    pytest.skip(message)


@pytest.fixture(scope="session")
def browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        browser_missing(str(exc))
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # the browser is not installed
            browser_missing(type(exc).__name__)
        yield b
        b.close()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def page_at(browser):
    """page_at(model) -> (page, base_url, console_errors): the app served with this fake model."""
    import uvicorn
    from e_helpers import TODAY

    from ccva.web.app import create_app
    from ccva.web.settings import Settings

    servers, contexts = [], []

    def start(model):
        app = create_app(Settings(api_key_present=True), lambda: model, today_fn=lambda: TODAY)
        port = _free_port()
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        )
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.05)
        servers.append(server)
        context = browser.new_context()
        contexts.append(context)
        page = context.new_page()
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        base = f"http://127.0.0.1:{port}"
        page.goto(base + "/")
        return page, base, errors

    yield start
    for context in contexts:
        context.close()
    for server in servers:
        server.should_exit = True
