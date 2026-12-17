"""Helpers for the evaluation tests (named uniquely: other test folders have their own helpers)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "agent"))

from a_helpers import AVION, TODAY, WS  # noqa: E402

__all__ = ["AVION", "TODAY", "WS"]
