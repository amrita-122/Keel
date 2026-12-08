"""Apply on the real scratch site with the real Keel Postgres (Phase 2 acceptance criteria 2-4, step 2.5a).

Isolation: a throwaway database `keel_it_<hex>` is created on Keel Postgres, migrated with Alembic, and dropped at
the end, so Keel's own data is never touched. ERPNext objects are Roles with unique names, deleted afterwards.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from conftest import SITE, _scratch_password  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
from pydantic import JsonValue
from sqlalchemy.orm import Session, sessionmaker

from keel_config.apply import apply_run, approve, save_plan
from keel_config.db import Operation, OpState, RunStatus, upgrade
from keel_config.plan import compute_plan
from keel_config.settings import KeelDbSettings
from keel_config.undo import NotReversible, undo_run
from keel_erpnext import ErpClient, PasswordAuth, scratch
from keel_erpnext.mapping import currency_value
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


# ---------------------------------------------------------------- step 2.5b: undo, permissions, DocType, revise


def _admin_http(site: str) -> httpx.Client:
    """Test-only cleanup outside Keel's client (Keel never calls `reset`): a logged-in Administrator session."""
    h = httpx.Client(base_url=scratch(site).base_url, headers={"Host": site}, timeout=30)
    login = {"usr": "Administrator", "pwd": _scratch_password().get_secret_value()}
    h.post("/api/method/login", data=login).raise_for_status()
    return h


def test_undo_reverses_an_update_and_a_create(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, roles: list[str]
) -> None:
    first, _ = plan_run(erp, sessions, spec, role_objs(roles[:1]))
    assert apply_run(sessions, first, spec=spec, client=erp, owner="it") is RunStatus.APPLIED
    run_id, plan = plan_run(erp, sessions, spec, role_objs(roles, desk=1))  # update role 0, create role 1
    assert [c.action.value for c in plan.changes] == ["update", "create"]
    assert apply_run(sessions, run_id, spec=spec, client=erp, owner="it") is RunStatus.APPLIED

    status = undo_run(sessions, run_id, client=erp, owner="it")
    assert status is RunStatus.UNDONE, [(o.keel_id, o.state, o.error) for o in ops(sessions, run_id)]
    assert erp.get_doc("Role", roles[0])["desk_access"] == 0  # restored
    assert erp.get_list("Role", filters=[["role_name", "=", roles[1]]]) == []  # deleted
    # The older run's record changed after it was applied (by the newer run and its undo): Keel cannot tell that
    # from someone else's edit, so undoing the older run is an undo_conflict, not a delete.
    assert undo_run(sessions, first, client=erp, owner="it") is RunStatus.NEEDS_HUMAN
    assert erp.get_list("Role", filters=[["role_name", "=", roles[0]]]) != []


def test_undo_conflict_leaves_the_other_change_in_place(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, roles: list[str]
) -> None:
    run_id, _ = plan_run(erp, sessions, spec, role_objs(roles))
    apply_run(sessions, run_id, spec=spec, client=erp, owner="it")
    doc = erp.get_doc("Role", roles[1])
    erp.update("Role", roles[1], {"two_factor_auth": 1}, expected_modified=doc["modified"])  # another session
    assert undo_run(sessions, run_id, client=erp, owner="it") is RunStatus.NEEDS_HUMAN
    assert erp.get_doc("Role", roles[1])["two_factor_auth"] == 1  # still there, not deleted
    assert [o.state for o in ops(sessions, run_id)] == [OpState.APPLIED, OpState.UNDO_CONFLICT]  # stopped first


def test_permission_through_the_permission_manager_keeps_standard_roles_then_undo(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec, roles: list[str]
) -> None:
    doctype = "Budget"
    assert erp.get_list("Custom DocPerm", filters=[["parent", "=", doctype]]) == [], "needs an uncustomised Budget"
    standard = {(r["role"], r["permlevel"], r["if_owner"]) for r in erp.get_doc("DocType", doctype)["permissions"]}
    key: dict[str, JsonValue] = {"parent": doctype, "role": roles[0], "permlevel": 0, "if_owner": 0}
    flags: dict[str, JsonValue] = {"read": 1, "write": 1, "create": 0, "submit": 0, "cancel": 0}
    objs = [
        *role_objs(roles[:1]),
        ImplementationObject(keel_id="it-perm", doctype="Custom DocPerm", natural_key=key, fields=flags,
                             realises=frozenset({"organization"})),
    ]  # fmt: skip
    try:
        run_id, _ = plan_run(erp, sessions, spec, objs)
        assert apply_run(sessions, run_id, spec=spec, client=erp, owner="it") is RunStatus.APPLIED
        custom = erp.get_list(
            "Custom DocPerm",
            fields=("role", "permlevel", "if_owner", "read", "write"),
            filters=[["parent", "=", doctype]],
        )
        assert {(r["role"], r["permlevel"], r["if_owner"]) for r in custom} == standard | {(roles[0], 0, 0)}
        mine = next(r for r in custom if r["role"] == roles[0])
        assert (mine["read"], mine["write"]) == (1, 1)
        again, plan2 = plan_run(erp, sessions, spec, objs)
        assert plan2.changes == ()

        assert undo_run(sessions, run_id, client=erp, owner="it") is RunStatus.UNDONE
        assert erp.get_list("Custom DocPerm", filters=[["role", "=", roles[0]]]) == []
        assert erp.get_list("Role", filters=[["role_name", "=", roles[0]]]) == []  # deletable once the row is gone
        assert again is not None
    finally:
        h = _admin_http(SITE)  # back to standard permissions (scratch only, outside Keel's client)
        try:
            reset = "/api/method/frappe.core.page.permission_manager.permission_manager.reset"
            h.post(reset, json={"doctype": doctype}).raise_for_status()
        finally:
            h.close()


def test_doctype_create_applies_and_is_not_undone(erp: ErpClient, sessions: sessionmaker[Session], spec: Spec) -> None:
    name = f"Keel IT Fund {TAG}"
    fields: dict[str, JsonValue] = {
        "module": "Accounts", "custom": 1, "autoname": "field:fund_name", "naming_rule": "By fieldname",
        "fields": [{"fieldname": "fund_name", "label": "Fund Name", "fieldtype": "Data", "reqd": 1, "unique": 1}],
    }  # fmt: skip
    obj = ImplementationObject(keel_id="it-doctype", doctype="DocType", natural_key={"name": name}, fields=fields,
                               realises=frozenset({"organization"}))  # fmt: skip
    try:
        run_id, plan = plan_run(erp, sessions, spec, [obj])
        assert plan.counts()["create"] == 1
        assert apply_run(sessions, run_id, spec=spec, client=erp, owner="it") is RunStatus.APPLIED
        erp.insert(name, {"fund_name": "General"})  # the table exists: DDL ran
        with pytest.raises(NotReversible, match="DDL"):
            undo_run(sessions, run_id, client=erp, owner="it")
    finally:
        for row in erp.get_list(name, fields=("name", "modified")) if _exists(erp, name) else []:
            erp.delete(name, str(row["name"]), expected_modified=str(row["modified"]))
        if _exists(erp, name):
            erp.delete("DocType", name, expected_modified=erp.get_doc("DocType", name)["modified"])


def _exists(erp: ErpClient, doctype: str) -> bool:
    return bool(erp.get_list("DocType", filters=[["name", "=", doctype]]))


CLONE = "harrison-probe.localhost"


def test_revise_budget_on_a_clone(sessions: sessionmaker[Session], spec: Spec) -> None:
    with ErpClient(scratch(CLONE), PasswordAuth("Administrator", _scratch_password())) as clone:
        try:
            budgets = clone.get_list("Budget", fields=("name",), filters=[["docstatus", "=", 1]])
        except Exception:  # noqa: BLE001
            pytest.skip(f"{CLONE} is not on the scratch bench (erp/stage1/clone_live_to_scratch.sh {CLONE})")
        if not budgets:
            pytest.skip(f"{CLONE} has no submitted budget")
        old = clone.get_doc("Budget", str(budgets[0]["name"]))
        key = {k: old[k] for k in ("company", "budget_against", "cost_center", "account", "from_fiscal_year",
                                   "to_fiscal_year")} | {"docstatus": 1}  # fmt: skip
        amount = currency_value(Decimal(str(old["budget_amount"])) + 1)
        obj = ImplementationObject(keel_id="it-budget", doctype="Budget", natural_key=key,
                                   fields={"budget_amount": amount}, realises=frozenset({"organization"}))  # fmt: skip
        plan = compute_plan([obj], ErpReader(clone), site=CLONE, requirements_hash=requirements_hash(spec))
        assert plan.changes[0].via == "erpnext.accounts.doctype.budget.budget.revise_budget"
        run_id = save_plan(sessions, plan, spec)
        assert apply_run(sessions, run_id, spec=spec, client=clone, owner="it") is RunStatus.APPLIED
        assert clone.get_doc("Budget", old["name"])["docstatus"] == 2
        (op,) = ops(sessions, run_id)
        new = clone.get_doc("Budget", str(op.erp_name))
        assert new["docstatus"] == 1 and new["revision_of"] == old["name"]
        assert Decimal(str(new["budget_amount"])) == Decimal(amount)
        again = compute_plan([obj], ErpReader(clone), site=CLONE, requirements_hash=requirements_hash(spec))
        assert again.changes == ()
        with pytest.raises(NotReversible, match="revise_budget"):
            undo_run(sessions, run_id, client=clone, owner="it")
