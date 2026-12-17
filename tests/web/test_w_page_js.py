"""The page's behaviour, run in Node with a stand-in DOM (skipped where Node is missing)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HARNESS = Path(__file__).parent / "js" / "harness.mjs"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def run(scenario: str) -> dict:
    out = subprocess.run(
        [NODE, str(HARNESS), scenario], capture_output=True, text=True, timeout=30, check=True
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_start_over_mid_reply_starts_a_clean_check():
    r = run("startover_mid_reply")
    assert "POST /api/sessions/S2/messages" in r["requests"]  # the new opening was sent
    assert r["busy"] is False
    assert "new first question" in r["chat"]
    assert "old reply" not in r["chat"]  # the old stream no longer writes into the new chat
    assert r["messages_left_hidden"] is True  # 19 left: the old "3 left" was not shown
    assert r["result_shown"] is False  # the old "finished" did not load a result


def test_result_is_loaded_again_after_a_failed_fetch():
    r = run("result_retry")
    assert r["result_calls"] == 2
    assert r["result_shown"] is True
