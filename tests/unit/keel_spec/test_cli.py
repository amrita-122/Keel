"""`python -m keel_spec check`: exit codes and output."""

from __future__ import annotations

from pathlib import Path

import pytest

from keel_spec.__main__ import main

EXAMPLE = Path(__file__).resolve().parents[3] / "packages/keel_spec/examples/example-village.yaml"


def test_check_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(EXAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "OK spec_version 1, 1 open question(s)" in out and "requirements hash sha256:" in out


def test_check_invalid(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema_version: 1\nspec_version: 1\n")
    assert main(["check", str(bad)]) == 1
    assert "INVALID" in capsys.readouterr().err


def test_check_missing_file() -> None:
    assert main(["check", "/nonexistent/spec.yaml"]) == 1


def test_usage() -> None:
    assert main([]) == 2
