"""The CI gate: every recorded live conversation passes, or fails only as listed."""

import pytest

from ccva.eval.checks import run_checks
from ccva.eval.expected import ROOT
from ccva.eval.personas import RUNS
from ccva.eval.record import replay
from ccva.eval.report import compare, load_known

RECORDINGS = sorted((ROOT / "eval" / "recordings").glob("*.json"))
KNOWN = ROOT / "eval" / "known_failures.json"


@pytest.mark.parametrize("path", RECORDINGS, ids=lambda p: p.stem)
def test_recorded_conversation_passes_or_is_a_known_failure(path):
    conv = replay(path)
    found = {(conv.card_id, conv.persona): run_checks(conv)}
    assert compare(found, load_known(KNOWN)) == []


def test_every_run_has_a_recording():
    assert {p.stem for p in RECORDINGS} == {f"{c}__{p}" for c, p in RUNS}
