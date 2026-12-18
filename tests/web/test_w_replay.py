"""Phase 8: a recorded eval conversation replays through the web API (for the screenshots)."""

import importlib.util
import json
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from w_helpers import AVION

from ccva.web.app import create_app
from ccva.web.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
RECORDING = ROOT / "eval" / "recordings" / f"{AVION}__light.json"


def _screenshots():
    spec = importlib.util.spec_from_file_location(
        "screenshots", ROOT / "scripts" / "screenshots.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_recording_reaches_a_result_through_the_web_api():
    shots = _screenshots()
    app = create_app(
        Settings(api_key_present=True, min_seconds_between_messages=0),
        shots.replay_factory(RECORDING),
        today_fn=lambda: date.fromisoformat(json.loads(RECORDING.read_text())["today"]),
    )
    client = TestClient(app)
    r = client.post("/api/sessions", json={"card_id": AVION})
    assert r.status_code == 201, r.text
    sid = r.json()["session_id"]
    for message in json.loads(RECORDING.read_text())["user_messages"]:
        reply = client.post(f"/api/sessions/{sid}/messages", json={"text": message})
        assert "event: error" not in reply.text, message
    result = client.get(f"/api/sessions/{sid}/result")
    assert result.status_code == 200
    assert result.json()["ranges"]["year1"]["mid"] == "550.00"
