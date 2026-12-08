"""`python -m keel_config diff` and ScratchSettings, without a network."""

from __future__ import annotations

from pathlib import Path

import pytest

import keel_config.__main__ as cli
from keel_config.plan import Plan, render
from keel_config.settings import ScratchSettings
from keel_erpnext.mapping import Unsupported

EXAMPLE = Path(__file__).resolve().parents[3] / "packages" / "keel_spec" / "examples" / "example-village.yaml"
SECRET = "scratch-secret-should-never-appear-5d1e"


class _Exploding:
    def __init__(self, *a: object, **k: object) -> None:
        raise AssertionError("credentials were read")


@pytest.mark.parametrize(
    "site", ["harrison.localhost", "example.com", "a/b.localhost"]
)  # live name, not local, path injection
def test_refused_target_never_reads_credentials(
    site: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "ScratchSettings", _Exploding)
    assert cli.main(["diff", str(EXAMPLE), "--site", site]) == 1
    assert "TargetRefused" in capsys.readouterr().err


def test_invalid_spec_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "ScratchSettings", _Exploding)
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema_version: 1\nammount: 3\n")
    assert cli.main(["diff", str(bad), "--site", "scratch-test.localhost"]) == 1
    assert "spec:" in capsys.readouterr().err


def test_settings_reject_placeholder_and_hide_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KEEL_SCRATCH_ADMIN_PASSWORD", "change-me")
    with pytest.raises(ValueError, match="placeholder") as e:
        ScratchSettings()  # pyright: ignore[reportCallIssue]
    assert "change-me" not in str(e.value).split("placeholder")[0]
    monkeypatch.setenv("KEEL_SCRATCH_ADMIN_PASSWORD", SECRET)
    s = ScratchSettings()  # pyright: ignore[reportCallIssue]
    assert s.admin_password.get_secret_value() == SECRET
    assert SECRET not in repr(s) and SECRET not in str(s) and SECRET not in s.model_dump_json()


def test_settings_error_message_has_no_secret(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("KEEL_SCRATCH_ADMIN_PASSWORD", "change-me")
    assert cli.main(["diff", str(EXAMPLE), "--site", "scratch-test.localhost"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("settings:") and "change-me" not in err


def test_blocked_plan_render() -> None:
    plan = Plan(
        site="s.localhost",
        requirements_hash="sha256:x",
        items=(),
        unsupported=(Unsupported("budget-x", "erpnext_cannot", "why", "P23"),),
    )
    assert plan.blocked
    text = render(plan)
    assert "BLOCKED: 1 item(s)" in text and "budget-x [erpnext_cannot]: why (evidence: P23)" in text


def test_approve_records_only_after_typed_confirmation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import sqlalchemy as sa
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from keel_config.db import Approval, upgrade

    engine = sa.create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    upgrade(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(cli, "_sessions", lambda: sessions)

    assert cli.main(["approve", str(EXAMPLE)], ask=lambda _p: "yes") == 1  # anything but "approve" declines
    with sessions() as s:
        assert s.scalars(sa.select(Approval)).all() == []
    assert cli.main(["approve", str(EXAMPLE)], ask=lambda _p: "approve") == 0
    out = capsys.readouterr().out
    assert "requirements hash: sha256:" in out and "approved by" in out
    with sessions() as s:
        (a,) = s.scalars(sa.select(Approval)).all()
    assert a.client == "example-village" and a.requirements_hash.startswith("sha256:")


def test_undo_does_nothing_without_typed_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlalchemy as sa
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from keel_config.db import Run, RunStatus, upgrade

    engine = sa.create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    upgrade(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as s:
        run = Run(site="scratch-test.localhost", client="c", spec_version=1, requirements_hash="sha256:x",
                  plan_hash="sha256:y", status=RunStatus.APPLIED)  # fmt: skip
        s.add(run)
        s.flush()
        run_id = run.id
    monkeypatch.setattr(cli, "_sessions", lambda: sessions)

    def no_erp(_target: object) -> object:
        raise AssertionError("ERPNext must not be contacted")

    monkeypatch.setattr(cli, "_client", no_erp)
    assert cli.main(["undo", str(run_id)], ask=lambda _p: "yes") == 1
    with sessions() as s:
        assert s.get_one(Run, run_id).status is RunStatus.APPLIED
