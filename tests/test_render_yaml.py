"""Phase 8: the Render Blueprint pins the release settings, and its start command really runs."""

import os
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RENDER = ROOT / "render.yaml"


def start_command() -> str:
    match = re.search(r"^\s*startCommand:\s*(.+)$", RENDER.read_text(), re.MULTILINE)
    assert match, "render.yaml has no startCommand"
    return match.group(1).strip().strip('"')


def test_blueprint_pins_the_release_settings():
    text = RENDER.read_text()
    for needed in (
        "type: web",
        "runtime: python",
        "plan: free",
        "uv sync --frozen --no-dev",
        "--no-access-log",
        "healthCheckPath: /api/cards",
        "autoDeployTrigger: checksPass",
    ):
        assert needed in text, needed
    assert re.search(r"key: ANTHROPIC_API_KEY\s+sync: false", text)
    assert re.search(r'key: DAILY_SPEND_LIMIT_USD\s+value: "3"', text)
    assert re.search(r'key: TRUSTED_PROXY_HOPS\s+value: "1"', text)
    assert re.search(r"key: CARD_REQUESTS_TOKEN\s+sync: false", text)
    assert re.search(r"key: CARD_REQUESTS_REPO\s+sync: false", text)
    assert "github_pat" not in text
    assert "sk-ant" not in text
    assert "--workers" not in start_command().replace("--workers 1", "")


def test_python_version_is_one_ci_tests():
    # Render defaults to a newer Python than CI tests (3.11, 3.13). 3.11 matches the local .venv.
    assert (ROOT / ".python-version").read_text().strip() == "3.11"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_start_command_serves_the_app_on_port():
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"} | {"PORT": str(port)}
    proc = subprocess.Popen(
        ["bash", "-c", start_command()],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        cards = None
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and cards is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/cards") as r:
                    cards = r.read().decode()
            except OSError:
                time.sleep(0.3)
        assert cards is not None, "the start command never served /api/cards"
        assert cards.count('"id"') == 5
    finally:
        proc.terminate()
        output, _ = proc.communicate(timeout=10)
    assert "GET /api/cards" not in output  # access log is off: no IP or path lines
