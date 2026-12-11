"""Task 1: the profile and result models, and the calculator's import boundary."""

import ast
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from ccva.calculator import MoneyRange, SpendingProfile

CALCULATOR_SRC = Path(__file__).parents[2] / "src" / "ccva" / "calculator"


def test_profile_defaults():
    profile = SpendingProfile()
    assert profile.spend("grocery") == 0
    assert profile.total_monthly_spend == 0
    assert profile.redemption_style is None
    assert profile.carried_balance == 0
    assert profile.additional_cards == 0


def test_profile_total_includes_foreign_currency():
    profile = SpendingProfile(monthly_spend={"grocery": 100, "foreign_currency": 50})
    assert profile.total_monthly_spend == Decimal(150)
    assert profile.spend("foreign_currency") == Decimal(50)


@pytest.mark.parametrize(
    "bad",
    [
        {"monthly_spend": {"grocery": -1}},
        {"monthly_spend": {"groceries": 10}},
        {"additional_cards": -1},
        {"carried_balance": -5},
    ],
)
def test_profile_rejects_bad_input(bad):
    with pytest.raises(ValidationError):
        SpendingProfile(**bad)


def test_personas_match_design(light_profile, heavy_profile):
    assert light_profile.total_monthly_spend == 1000
    assert heavy_profile.total_monthly_spend == 4850


def test_money_range_add_and_flat():
    total = MoneyRange.flat(Decimal(5)) + MoneyRange(low=1, mid=2, high=3)
    assert total == MoneyRange(low=6, mid=7, high=8)


def _imported_modules(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # a relative import stays inside the package
                names.add("ccva.calculator")
            elif node.module:
                names.add(node.module)
    return names


def test_calculator_imports_only_allowed_modules():
    """PLAN Phase 2: the calculator imports nothing from the agent or web code."""
    files = sorted(CALCULATOR_SRC.glob("*.py"))
    assert files, "the calculator package should exist"
    for path in files:
        for name in _imported_modules(path):
            top = name.split(".")[0]
            allowed = (
                top in sys.stdlib_module_names
                or top == "pydantic"
                or name.startswith(("ccva.cards", "ccva.calculator"))
            )
            assert allowed, f"{path.name} imports {name}"
