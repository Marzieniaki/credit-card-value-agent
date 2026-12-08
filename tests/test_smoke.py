"""Smoke test: the package installs and imports."""

import ccva


def test_package_imports_and_has_version():
    assert ccva.__version__ == "0.1.0"
