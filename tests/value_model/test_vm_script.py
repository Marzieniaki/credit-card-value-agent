"""Task 5: the drafting script, run with a fake client (no network, no key)."""

import importlib.util
from pathlib import Path

import pytest
from vm_helpers import FakeClient, answer_for, good_model

from ccva.value_model import load_value_model
from ccva.value_model.draft import DriverWording
from ccva.value_model.store import dump_value_model

SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "draft_value_models.py"
AVION = "rbc_avion_visa_infinite"


@pytest.fixture
def script(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("draft_value_models", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "OUT_DIR", tmp_path)
    return module


def test_without_key_exits_1(script, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert script.main(["--force"]) == 1
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().out


def test_writes_one_card_with_fake_client(script, real_cards, tmp_path, capsys):
    card = real_cards[AVION]
    code = script.main(["--card", AVION], client_factory=lambda: FakeClient(answer_for(card)))
    assert code == 0
    assert load_value_model(tmp_path / f"{AVION}.json", card).card_id == AVION
    assert f"{AVION}: 1200 in / 300 out tokens" in capsys.readouterr().out
    assert [p.name for p in tmp_path.iterdir()] == [f"{AVION}.json"]


def test_bad_answer_writes_nothing(script, real_cards, tmp_path, capsys):
    card = real_cards[AVION]
    bad = answer_for(card, {"perk:dashpass": None})
    assert script.main(["--card", AVION], client_factory=lambda: FakeClient(bad)) == 1
    assert list(tmp_path.iterdir()) == []
    assert "missing" in capsys.readouterr().out


def test_unknown_card_exits_1(script, capsys):
    assert script.main(["--card", "no_such_card"], client_factory=lambda: None) == 1
    assert "no_such_card" in capsys.readouterr().out


def test_nothing_to_do(script, real_cards, tmp_path, capsys):
    for card in real_cards.values():
        (tmp_path / f"{card.id}.json").write_text(dump_value_model(good_model(card)))
    assert script.main([], client_factory=lambda: pytest.fail("no call expected")) == 0
    assert "All value models are current." in capsys.readouterr().out


def test_drafts_only_missing_or_stale(script, real_cards, tmp_path):
    for card in real_cards.values():
        if card.id != AVION:
            (tmp_path / f"{card.id}.json").write_text(dump_value_model(good_model(card)))
    clients = []

    def factory():
        clients.append(FakeClient(answer_for(real_cards[AVION])))
        return clients[-1]

    assert script.main([], client_factory=factory) == 0
    assert sum(len(c.calls) for c in clients) == 1


def test_force_redrafts_current_cards(script, real_cards, tmp_path):
    card = real_cards[AVION]
    (tmp_path / f"{AVION}.json").write_text(dump_value_model(good_model(card)))
    wording = answer_for(
        card,
        {
            "spend:travel": DriverWording(
                driver_id="spend:travel", question="New?", typical_chance=None
            )
        },
    )
    assert (
        script.main(["--card", AVION, "--force"], client_factory=lambda: FakeClient(wording)) == 0
    )
    model = load_value_model(tmp_path / f"{AVION}.json", card)
    assert model.drivers[0].question == "New?"
