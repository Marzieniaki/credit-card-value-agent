"""Task 4: the scripts/eval.py command, end to end with the fake model (no cost)."""

import importlib.util
import json
from pathlib import Path

from e_helpers import AVION, TODAY, AutoModel

SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "eval.py"
spec = importlib.util.spec_from_file_location("eval_script", SCRIPT)
eval_script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_script)


def folder(tmp_path, known=()):
    (tmp_path / "recordings").mkdir()
    (tmp_path / "reports").mkdir()
    (tmp_path / "known_failures.json").write_text(json.dumps(list(known)))
    return tmp_path


def live(tmp_path, **switches):
    return eval_script.main(
        ["--live", "--card", AVION, "--persona", "light"],
        eval_dir=tmp_path,
        client_factory=lambda: AutoModel(AVION, "light", **switches),
        today=TODAY,
    )


def test_live_then_replay(tmp_path, capsys):
    d = folder(tmp_path)
    assert live(d) == 0
    assert (d / "recordings" / f"{AVION}__light.json").exists()
    assert (d / "reports" / f"{TODAY.isoformat()}-live.md").exists()
    assert eval_script.main(["--card", AVION], eval_dir=d) == 0
    assert "1 of 1 conversations passed" in capsys.readouterr().out


def test_unlisted_failure_exits_1(tmp_path):
    d = folder(tmp_path)
    assert live(d, result_extra=" I recommend this card.") == 1


def test_listed_failure_exits_0_and_shows_as_known(tmp_path, capsys):
    entry = {
        "card_id": AVION,
        "persona": "light",
        "check": "banned",
        "reason": "test",
        "date": "2026-12-17",
    }
    d = folder(tmp_path, [entry])
    assert live(d, result_extra=" I recommend this card.") == 0
    assert "known failure" in capsys.readouterr().out


def test_listed_failure_that_now_passes_exits_1(tmp_path, capsys):
    entry = {
        "card_id": AVION,
        "persona": "light",
        "check": "banned",
        "reason": "test",
        "date": "2026-12-17",
    }
    d = folder(tmp_path, [entry])
    assert live(d) == 1
    assert "now passes" in capsys.readouterr().out
