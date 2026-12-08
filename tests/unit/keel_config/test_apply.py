"""Approve, store and apply plans against the stateful fake ERPNext, with the schema built by the Alembic migration
on SQLite in memory. Covers Phase 2 acceptance criteria 2-5 at unit level (integration on scratch + Postgres is
separate)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from fake_erp import SITE, FakeErp  # pyright: ignore[reportImplicitRelativeImport]
from pydantic import JsonValue
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from keel_config.apply import (
    NotApproved,
    OutcomeUnknown,
    PlanRefused,
    RequirementsChanged,
    RunBusy,
    RunNotResumable,
    UnsupportedOperation,
    apply_run,
    approve,
    save_plan,
)
from keel_config.db import IdMap, Operation, OpState, Run, RunStatus, upgrade
from keel_config.plan import compute_plan
from keel_erpnext.mapping import Unsupported
from keel_erpnext.reader import ErpReader
from keel_spec import requirements_hash
from keel_spec.models import (
    FiscalYear,
    ImplementationObject,
    Organization,
    Provenance,
    Requirements,
    Source,
    SourceKind,
    Spec,
)

ME = "unit-owner"


def memory_sessions() -> Iterator[sessionmaker[Session]]:
    engine = sa.create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    upgrade(engine)  # the real migration, not create_all
    yield sessionmaker(engine, expire_on_commit=False)
    engine.dispose()


def approved_spec(sessions: sessionmaker[Session]) -> Spec:
    sp = make_spec()
    approve(sessions, sp, approved_by="amrita")
    return sp


@pytest.fixture
def sessions() -> Iterator[sessionmaker[Session]]:
    yield from memory_sessions()


def make_spec(year_end: str = "2026-12-31", version: int = 1) -> Spec:
    import datetime as dt

    req = Requirements(
        organization=Organization(name="Testville", abbreviation="TV", country="Canada", currency="CAD"),
        fiscal_years=(FiscalYear(id="fy-2026", start=dt.date(2026, 1, 1), end=dt.date.fromisoformat(year_end)),),
    )
    source = Source(kind=SourceKind.HUMAN_ANSWER, document="t", location="t")
    prov = {"fy-2026": Provenance(sources=(source,), status="assumed")}
    return Spec(schema_version=1, spec_version=version, client="testville", requirements=req, provenance=prov)


def obj(keel_id: str, doctype: str, key: dict[str, JsonValue], fields: dict[str, JsonValue]) -> ImplementationObject:
    return ImplementationObject(
        keel_id=keel_id, doctype=doctype, natural_key=key, fields=fields, realises=frozenset({"fy-2026"})
    )


OBJS = [
    obj("cc-a", "Cost Center", {"cost_center_name": "A"}, {"is_group": 0}),
    obj("cc-b", "Cost Center", {"cost_center_name": "B"}, {"is_group": 0}),
    obj("role-x", "Role", {"role_name": "X"}, {"desk_access": 1}),
]


def planned(erp: FakeErp, sessions: sessionmaker[Session], spec: Spec, objs: list[ImplementationObject] = OBJS) -> Any:
    with erp.client() as c:
        plan = compute_plan(objs, ErpReader(c), site=SITE, requirements_hash=requirements_hash(spec))
    return save_plan(sessions, plan, spec)


def run_apply(erp: FakeErp, sessions: sessionmaker[Session], run_id: Any, spec: Spec, **kw: Any) -> RunStatus:
    with erp.client() as c:
        return apply_run(sessions, run_id, spec=spec, client=c, owner=ME, **kw)


def ops(sessions: sessionmaker[Session], run_id: Any) -> list[Operation]:
    with sessions() as s:
        return list(s.scalars(sa.select(Operation).where(Operation.run_id == run_id).order_by(Operation.step)))


def run_row(sessions: sessionmaker[Session], run_id: Any) -> Run:
    with sessions() as s:
        return s.get_one(Run, run_id)


@pytest.fixture
def spec(sessions: sessionmaker[Session]) -> Spec:
    return approved_spec(sessions)


def test_apply_creates_everything_then_second_plan_is_all_none_with_zero_writes(
    sessions: sessionmaker[Session], spec: Spec
) -> None:
    erp = FakeErp()
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1)  # exists but differs → update
    run_id = planned(erp, sessions, spec)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    assert [(m, d) for m, d, _ in erp.writes] == [("POST", "Cost Center"), ("PUT", "Cost Center"), ("POST", "Role")]
    rows = ops(sessions, run_id)
    assert [(o.keel_id, o.action, o.state) for o in rows] == [
        ("cc-a", "create", OpState.APPLIED),
        ("cc-b", "update", OpState.APPLIED),
        ("role-x", "create", OpState.APPLIED),
    ]
    b = rows[1]
    assert b.before == {"name": "B - TV", "modified": b.expected_modified, "is_group": 1}
    assert b.after is not None and b.after["is_group"] == 0 and b.modified_after == b.after["modified"]
    assert all(o.idempotency_key.startswith("sha256:") for o in rows) and len({o.idempotency_key for o in rows}) == 3
    with sessions() as s:
        assert {(m.keel_id, m.erp_name) for m in s.scalars(sa.select(IdMap))} == {
            ("cc-a", "COST-CENTER-00002"), ("cc-b", "B - TV"), ("role-x", "ROLE-00001"),
        }  # fmt: skip

    writes = len(erp.writes)
    again = planned(erp, sessions, spec)
    assert ops(sessions, again) == []  # all "none"
    assert run_apply(erp, sessions, again, spec) is RunStatus.APPLIED
    assert len(erp.writes) == writes  # zero writes
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED and len(erp.writes) == writes  # re-apply: no-op


def test_unapproved_or_changed_requirements_refused_before_any_write(sessions: sessionmaker[Session]) -> None:
    erp = FakeErp()
    unapproved = make_spec()
    run_id = planned(erp, sessions, unapproved)
    with pytest.raises(NotApproved):
        run_apply(erp, sessions, run_id, unapproved)
    approve(sessions, unapproved, approved_by="amrita")
    other = make_spec(year_end="2026-12-30")
    approve(sessions, other, approved_by="amrita")
    with pytest.raises(RequirementsChanged):
        run_apply(erp, sessions, run_id, other)  # approved, but not the requirements this run was planned from
    assert erp.writes == []
    assert run_row(sessions, run_id).status is RunStatus.PLANNED


def test_spec_version_change_alone_does_not_need_a_new_approval(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    run_id = planned(erp, sessions, spec)
    assert run_apply(erp, sessions, run_id, make_spec(version=2)) is RunStatus.APPLIED  # same requirements hash


def test_blocked_or_foreign_plans_are_not_stored(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    with erp.client() as c:
        plan = compute_plan(OBJS, ErpReader(c), site=SITE, requirements_hash=requirements_hash(spec),
                            unsupported=[Unsupported("x", "erpnext_cannot", "r", "e")])  # fmt: skip
        with pytest.raises(PlanRefused, match="blocked"):
            save_plan(sessions, plan, spec)
        foreign = compute_plan(OBJS, ErpReader(c), site=SITE, requirements_hash="sha256:" + "1" * 64)
        with pytest.raises(PlanRefused, match="different spec"):
            save_plan(sessions, foreign, spec)


def test_conflicting_edit_between_plan_and_apply_is_detected_not_overwritten(
    sessions: sessionmaker[Session], spec: Spec
) -> None:
    erp = FakeErp()
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1)
    run_id = planned(erp, sessions, spec)
    erp.edit("Cost Center", "B - TV", is_group=1, disabled=1)  # someone else edits after the plan
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert erp.docs["Cost Center"]["B - TV"]["disabled"] == 1 and erp.docs["Cost Center"]["B - TV"]["is_group"] == 1
    rows = ops(sessions, run_id)
    assert [o.state for o in rows] == [OpState.APPLIED, OpState.FAILED, OpState.PLANNED]  # stops at the conflict
    assert rows[1].error.startswith("conflict")
    run = run_row(sessions, run_id)
    assert run.status is RunStatus.NEEDS_HUMAN and "cc-b" in run.reason and run.lease_owner is None
    with pytest.raises(RunNotResumable):
        run_apply(erp, sessions, run_id, spec)


def test_record_created_by_someone_else_after_the_plan_is_a_conflict(
    sessions: sessionmaker[Session], spec: Spec
) -> None:
    erp = FakeErp()
    run_id = planned(erp, sessions, spec)
    erp.add("Cost Center", "A - TV", cost_center_name="A", is_group=0)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert ops(sessions, run_id)[0].error.startswith("conflict") and erp.writes == []


class Crash(Exception):
    pass


def test_crash_after_a_write_resumes_without_writing_it_again(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1)
    run_id = planned(erp, sessions, spec)

    def crash_on(keel_id: str) -> Any:
        def hook(k: str) -> None:
            if k == keel_id:
                raise Crash(k)

        return hook

    with pytest.raises(Crash):
        run_apply(erp, sessions, run_id, spec, after_write=crash_on("cc-a"))  # create landed, log not updated
    with pytest.raises(Crash):
        run_apply(erp, sessions, run_id, spec, after_write=crash_on("cc-b"))  # update landed, log not updated
    assert [o.state for o in ops(sessions, run_id)] == [OpState.APPLIED, OpState.APPLYING, OpState.PLANNED]
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    assert [(m, d) for m, d, _ in erp.writes] == [("POST", "Cost Center"), ("PUT", "Cost Center"), ("POST", "Role")]
    rows = ops(sessions, run_id)
    assert rows[1].error == "recovered after an interrupted write" and rows[0].attempts == 1 and rows[1].attempts == 1


def test_lost_response_is_unknown_then_resolved_by_reading(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    run_id = planned(erp, sessions, spec)
    erp.lose_response.add("POST")
    with pytest.raises(OutcomeUnknown):
        run_apply(erp, sessions, run_id, spec)
    assert ops(sessions, run_id)[0].state is OpState.APPLYING and run_row(sessions, run_id).lease_owner is None
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    assert sum(1 for _m, d, _n in erp.writes if d == "Cost Center") == 2  # cc-a once (not re-created), cc-b once


def test_write_that_never_happened_is_made_on_resume(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    run_id = planned(erp, sessions, spec)

    def refuse() -> None:
        raise httpx.ConnectError("connection refused")

    erp.fail_next["POST"] = refuse
    with pytest.raises(OutcomeUnknown):
        run_apply(erp, sessions, run_id, spec)
    assert erp.writes == []
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    assert len(erp.writes) == 3


def test_resume_refuses_when_someone_else_changed_the_record(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1)
    run_id = planned(erp, sessions, spec)

    def crash(k: str) -> None:
        if k == "cc-b":
            raise Crash(k)

    with pytest.raises(Crash):
        run_apply(erp, sessions, run_id, spec, after_write=crash)
    erp.edit("Cost Center", "B - TV", is_group=1)  # someone reverts our write before we recorded it
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert "someone else changed it" in ops(sessions, run_id)[1].error


def test_doctype_field_changes_refused_before_any_write(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("DocType", "Fund", custom=1, fields=[{"fieldname": "fund_name", "fieldtype": "Data"}])
    change = obj("dt-fund", "DocType", {"name": "Fund"}, {"fields": [{"fieldname": "code", "fieldtype": "Data"}]})
    run_id = planned(erp, sessions, spec, [*OBJS, change])
    with pytest.raises(UnsupportedOperation, match="dt-fund"):
        run_apply(erp, sessions, run_id, spec)
    assert erp.writes == []


def test_another_owner_holding_the_lease_blocks_apply(sessions: sessionmaker[Session], spec: Spec) -> None:
    import datetime as dt

    erp = FakeErp()
    run_id = planned(erp, sessions, spec)
    with sessions.begin() as s:
        r = s.get_one(Run, run_id)
        r.lease_owner, r.lease_until = "other", dt.datetime.now(dt.UTC) + dt.timedelta(minutes=5)
    with pytest.raises(RunBusy):
        run_apply(erp, sessions, run_id, spec)
    assert erp.writes == []


def test_wrong_site_refused(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    run_id = planned(erp, sessions, spec)
    with sessions.begin() as s:
        s.get_one(Run, run_id).site = "elsewhere.localhost"
    with pytest.raises(Exception, match="not unit.localhost"):
        run_apply(erp, sessions, run_id, spec)


def test_log_never_contains_unmanaged_fields_or_secrets(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1, api_secret="sk-never-log-me",
            password="pw-never-log-me")  # fmt: skip
    run_id = planned(erp, sessions, spec)
    run_apply(erp, sessions, run_id, spec)
    with sessions() as s:
        dumped = json.dumps(
            [[o.natural_key, o.desired, o.before, o.after, o.error] for o in s.scalars(sa.select(Operation))]
        )
    assert "never-log-me" not in dumped and "api_secret" not in dumped and "unit-password" not in dumped
