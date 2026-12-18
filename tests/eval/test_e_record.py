"""Task 4: recording a live conversation and replaying it for free."""

import json

from e_helpers import AVION, TODAY, AutoModel

from ccva.agent.result import build_result
from ccva.eval.checks import run_checks
from ccva.eval.record import (
    OUT_OF_DATE,
    RecordingClient,
    fingerprint,
    live_one,
    replay,
    save_recording,
)
from ccva.eval.run import run_conversation


def record(tmp_path, persona="light", **switches):
    rec = RecordingClient(AutoModel(AVION, persona, **switches))
    conv = run_conversation(AVION, persona, rec, TODAY)
    path = tmp_path / f"{AVION}__{persona}.json"
    save_recording(path, conv, rec.turns)
    return conv, path


def test_record_then_replay_gives_the_same_conversation(tmp_path):
    conv, path = record(tmp_path)
    again = replay(path)
    assert again.error is None
    assert again.user_messages == conv.user_messages
    assert again.replies == conv.replies
    assert build_result(again.session) == build_result(conv.session)
    assert again.session.tokens == conv.session.tokens
    assert run_checks(again) == []


def test_recording_keeps_what_is_needed(tmp_path):
    _, path = record(tmp_path)
    saved = json.loads(path.read_text())
    assert saved["card_id"] == AVION and saved["persona"] == "light"
    assert saved["today"] == TODAY.isoformat()
    assert saved["model"] == "claude-opus-5-5"
    assert saved["fingerprint"] == fingerprint(TODAY)
    assert saved["turns"] and {"content", "stop_reason", "usage"} <= set(saved["turns"][0])


def test_changed_fingerprint_is_out_of_date(tmp_path):
    _, path = record(tmp_path)
    saved = json.loads(path.read_text())
    saved["fingerprint"] = "0" * 64
    path.write_text(json.dumps(saved))
    assert replay(path).error == OUT_OF_DATE


def test_missing_turn_is_out_of_date_not_a_crash(tmp_path):
    _, path = record(tmp_path)
    saved = json.loads(path.read_text())
    saved["turns"] = saved["turns"][:-1]
    path.write_text(json.dumps(saved))
    assert replay(path).error == OUT_OF_DATE


def test_different_user_messages_are_out_of_date(tmp_path):
    _, path = record(tmp_path)
    saved = json.loads(path.read_text())
    saved["user_messages"][1] = "something else"
    path.write_text(json.dumps(saved))
    assert replay(path).error == OUT_OF_DATE


def test_replay_uses_the_recorded_date(tmp_path):
    _, path = record(tmp_path)
    again = replay(path)
    assert again.today == TODAY and again.session.today == TODAY


def test_failed_live_conversation_is_not_saved(tmp_path):
    path = tmp_path / f"{AVION}__light.json"
    path.write_text("good recording")
    row = live_one(AVION, "light", AutoModel(AVION, "light", fail_at=2), TODAY, tmp_path)
    assert path.read_text() == "good recording"
    assert row.failures and "RuntimeError" in row.failures[0].evidence


def test_model_fault_is_saved_and_replays_the_same_fault(tmp_path):
    # Review finding: a stuck interview is Claude's fault, so it is recorded (and can be
    # listed as a known failure); only a crash of the API call itself is not saved.
    row = live_one(AVION, "light", AutoModel(AVION, "light", stuck=True), TODAY, tmp_path)
    assert row.failures and row.failures[0].evidence.startswith("stuck on")
    again = replay(tmp_path / f"{AVION}__light.json")
    assert again.error is not None and again.error.startswith("stuck on")


def test_successful_live_conversation_is_saved(tmp_path):
    row = live_one(AVION, "light", AutoModel(AVION, "light"), TODAY, tmp_path)
    assert row.failures == []
    assert replay(tmp_path / f"{AVION}__light.json").error is None
