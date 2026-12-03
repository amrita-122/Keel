"""Smoke test: the three Phase 2 packages install as workspace members and import."""

import importlib

import pytest


@pytest.mark.parametrize("name", ["keel_spec", "keel_erpnext", "keel_config"])
def test_package_imports(name: str) -> None:
    module = importlib.import_module(name)
    assert module.__doc__
