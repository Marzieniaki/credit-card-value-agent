"""Take the README screenshots by replaying a recorded live conversation through the page.

The replies are real Claude output from eval/recordings/, so this costs nothing and needs no
API key. Needs the browser for the page tests:

    PLAYWRIGHT_BROWSERS_PATH=0 uv run playwright install chromium
    PLAYWRIGHT_BROWSERS_PATH=0 uv run python scripts/screenshots.py
"""

import json
import socket
import sys
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from ccva.eval.record import ReplayClient

ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "eval" / "recordings" / "rbc_avion_visa_infinite__light.json"
IMAGES = ROOT / "docs" / "images"


def replay_factory(path: Path) -> Callable[[], ReplayClient]:
    """A client factory for create_app: the same replay client every time, so turns go in order."""
    client = ReplayClient(json.loads(path.read_text())["turns"])
    return lambda: client


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve(path: Path) -> str:
    import uvicorn

    from ccva.web.app import create_app
    from ccva.web.settings import Settings

    saved = json.loads(path.read_text())
    app = create_app(
        Settings(api_key_present=True, min_seconds_between_messages=0),
        replay_factory(path),
        today_fn=lambda: date.fromisoformat(saved["today"]),
    )
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}/"


def main(path: Path = RECORDING) -> None:
    from playwright.sync_api import expect, sync_playwright

    saved = json.loads(path.read_text())
    IMAGES.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 1400})
        page.goto(_serve(path))
        page.locator(f'input[value="{saved["card_id"]}"]').check()
        page.locator("#start-button").click()  # the page sends the opening message itself
        replies = page.locator("#chat-log .bubble:not(.user)")
        for i, message in enumerate(saved["user_messages"][1:], start=1):
            expect(page.locator("#message")).to_be_enabled(timeout=15000)
            if i == 4:
                page.screenshot(path=IMAGES / "demo-chat.png", full_page=True)
            if page.locator("#result-section").is_visible():
                break
            page.locator("#message").fill(message)
            page.locator("#message").press("Enter")
        expect(page.locator("#result-section")).to_be_visible(timeout=15000)
        page.locator("#result-section").screenshot(path=IMAGES / "demo-result.png")
        print(f"{replies.count()} replies shown; saved {IMAGES}/demo-chat.png and demo-result.png")
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else RECORDING)
