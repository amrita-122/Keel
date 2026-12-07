"""Apply on the real scratch site with the real Keel Postgres (Phase 2 acceptance criteria 2-4, step 2.5a).

Isolation: a throwaway database `keel_it_<hex>` is created on Keel Postgres, migrated with Alembic, and dropped at
the end, so Keel's own data is never touched. ERPNext objects are Roles with unique names, deleted afterwards.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from conftest import SITE  # pyright: ignore[reportImplicitRelativeImport]
from pydantic import JsonValue
from sqlalchemy.orm import Session, sessionmaker

from keel_config.apply import apply_run, approve, save_plan
from keel_config.db import Operation, OpState, RunStatus, upgrade
from keel_config.plan import compute_plan
from keel_config.settings import KeelDbSettings
from keel_erpnext import ErpClient
from keel_erpnext.reader import ErpReader
from keel_spec import requirements_hash
from keel_spec.models import ImplementationObject, Spec

pytestmark = pytest.mark.integration
TAG = secrets.token_hex(4)


@pytest.fixture(scope="module")
def sessions() -> Iterator[sessionmaker[Session]]:
    url = KeelDbSettings().url()  # pyright: ignore[reportCallIssue]
    admin = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    name = f"keel_it_{TAG}"
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    engine = sa.create_engine(url.set(database=name))
    try:
        upgrade(engine)
        yield sessionmaker(engine, expire_on_commit=False)
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


@pytest.fixture(scope="module")
def spec(sessions: sessionmaker[Session]) -> Spec:
    from pathlib import Path

    from keel_spec import load_spec

    sp = load_spec(Path(__file__).resolve().parents[2] / "packages/keel_spec/examples/example-village.yaml")
    approve(sessions, sp, approved_by="integration-test")
    return sp


@pytest.fixture
def roles(erp: ErpClient) -> Iterator[list[str]]:
    names = [f"Keel IT {TAG} {i}" for i in range(2)]
    yield names
    for n in names:
        try:
            d = erp.get_doc("Role", n)
            erp.delete("Role", n, expected_modified=d["modified"])
        except Exception:  # noqa: BLE001 - cleanup only; a leftover test role is harmless on scratch
            pass


def role_objs(names: list[str], desk: int = 0) -> list[ImplementationObject]:
    return [
        ImplementationObject(
            keel_id=f"it-role-{i}",
            doctype="Role",
            natural_key={"role_name": n},
            fields={"desk_access": desk, "disabled": 0},
            realises=frozenset({"organization"}),
        )
        for i, n in enumerate(names)
    ]


def plan_run(erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, objs: list[ImplementationObject]) -> Any:
    plan = compute_plan(objs, ErpReader(erp), site=SITE, requirements_hash=requirements_hash(spec))
    return save_plan(sessions, plan, spec), plan


def versions(erp: ErpClient, names: list[str]) -> int:
    filters: list[list[JsonValue]] = [["ref_doctype", "=", "Role"], ["docname", "in", list(names)]]
    return len(erp.get_list("Version", filters=filters))


def ops(sessions: sessionmaker[Session], run_id: Any) -> list[Operation]:
    with sessions() as s:
        return list(s.scalars(sa.select(Operation).where(Operation.run_id == run_id).order_by(Operation.step)))


def test_apply_then_second_run_makes_zero_writes(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, roles: list[str]
) -> None:
    run_id, plan = plan_run(erp, sessions, spec, role_objs(roles))
    assert plan.counts()["create"] == 2
    assert apply_run(sessions, run_id, spec=spec, client=erp, owner="it") is RunStatus.APPLIED
    assert [o.state for o in ops(sessions, run_id)] == [OpState.APPLIED, OpState.APPLIED]
    v = versions(erp, roles)

    again, plan2 = plan_run(erp, sessions, spec, role_objs(roles))
    assert plan2.counts()["none"] == 2 and ops(sessions, again) == []
    assert apply_run(sessions, again, spec=spec, client=erp, owner="it") is RunStatus.APPLIED
    assert versions(erp, roles) == v  # zero writes, counted from ERPNext's own Version rows


def test_conflicting_edit_between_plan_and_apply(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, roles: list[str]
) -> None:
    first, _ = plan_run(erp, sessions, spec, role_objs(roles))
    apply_run(sessions, first, spec=spec, client=erp, owner="it")
    run_id, plan = plan_run(erp, sessions, spec, role_objs(roles, desk=1))  # Keel plans desk_access 0 → 1
    assert plan.counts()["update"] == 2
    other = erp.get_doc("Role", roles[0])
    erp.update("Role", roles[0], {"two_factor_auth": 1}, expected_modified=other["modified"])  # another session
    assert apply_run(sessions, run_id, spec=spec, client=erp, owner="it") is RunStatus.NEEDS_HUMAN
    stored = erp.get_doc("Role", roles[0])
    assert stored["desk_access"] == 0 and stored["two_factor_auth"] == 1  # nothing overwritten
    rows = ops(sessions, run_id)
    assert rows[0].state is OpState.FAILED and "TimestampMismatchError" in rows[0].error
    assert rows[1].state is OpState.PLANNED


class Crash(Exception):
    pass


def test_crash_mid_apply_resumes_without_reapplying(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, roles: list[str]
) -> None:
    run_id, _ = plan_run(erp, sessions, spec, role_objs(roles))

    def crash(keel_id: str) -> None:
        if keel_id == "it-role-0":
            raise Crash(keel_id)

    with pytest.raises(Crash):
        apply_run(sessions, run_id, spec=spec, client=erp, owner="it", after_write=crash)
    assert [o.state for o in ops(sessions, run_id)] == [OpState.APPLYING, OpState.PLANNED]
    assert apply_run(sessions, run_id, spec=spec, client=erp, owner="it") is RunStatus.APPLIED
    rows = ops(sessions, run_id)
    assert rows[0].error == "recovered after an interrupted write" and rows[0].attempts == 1
    assert len(erp.get_list("Role", filters=[["role_name", "=", roles[0]]])) == 1  # created once
