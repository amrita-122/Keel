"""Step 2.5b at unit level: permissions through the permission manager, submitted-budget changes through
revise_budget, Workflow child rows keep unmanaged columns, DocType creation, and undo / undo_conflict."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fake_erp import FakeErp  # pyright: ignore[reportImplicitRelativeImport]
from pydantic import JsonValue
from sqlalchemy.orm import Session, sessionmaker
from test_apply import (  # pyright: ignore[reportImplicitRelativeImport]
    Crash,
    approved_spec,
    memory_sessions,
    obj,
    ops,
    planned,
    run_apply,
    run_row,
)

from keel_config.apply import OutcomeUnknown, RunNotResumable
from keel_config.db import IdMap, OpState, RunStatus
from keel_config.undo import NotReversible, undo_run
from keel_spec.models import ImplementationObject, Spec

FLAGS = ("read", "write", "create", "submit", "cancel")


@pytest.fixture
def sessions() -> Iterator[sessionmaker[Session]]:
    yield from memory_sessions()


@pytest.fixture
def spec(sessions: sessionmaker[Session]) -> Spec:
    return approved_spec(sessions)


def perm(role: str, **on: int) -> ImplementationObject:
    key: dict[str, JsonValue] = {"parent": "Budget", "role": role, "permlevel": 0, "if_owner": 0}
    return obj(f"perm-{role.lower().replace(' ', '-')}", "Custom DocPerm", key, {f: on.get(f, 0) for f in FLAGS})


def std(name: str, role: str, **on: int) -> dict[str, Any]:
    return {"name": name, "role": role, "permlevel": 0, "if_owner": 0, **{f: on.get(f, 0) for f in FLAGS}}


def budget_site() -> FakeErp:
    erp = FakeErp()
    erp.add("DocType", "Budget", permissions=[std("s1", "Accounts User", read=1), std("s2", "Accounts Manager",
            read=1, write=1, create=1, submit=1, cancel=1)])  # fmt: skip
    return erp


def rows(erp: FakeErp) -> dict[str, dict[str, Any]]:
    return {r["role"]: r for r in erp.docs.get("Custom DocPerm", {}).values()}


def undo(erp: FakeErp, sessions: sessionmaker[Session], run_id: Any, **kw: Any) -> RunStatus:
    with erp.client() as c:
        return undo_run(sessions, run_id, client=c, owner="unit-owner", **kw)


# ---------------------------------------------------------------- permissions


def test_permissions_on_an_uncustomised_doctype_keep_every_other_role(
    sessions: sessionmaker[Session], spec: Spec
) -> None:
    erp = budget_site()
    objs = [perm("Accounts User", read=1, write=1), perm("Clerk", read=1, create=1)]  # update from standard; add
    run_id = planned(erp, sessions, spec, objs)
    assert [(o.action, o.erp_name) for o in ops(sessions, run_id)] == [("update", "standard:s1"), ("create", None)]
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    r = rows(erp)
    assert set(r) == {"Accounts User", "Accounts Manager", "Clerk"}  # the manager's standard row was copied, kept
    assert r["Accounts Manager"]["cancel"] == 1
    assert (r["Accounts User"]["read"], r["Accounts User"]["write"]) == (1, 1)
    assert (r["Clerk"]["read"], r["Clerk"]["create"], r["Clerk"]["write"]) == (1, 1, 0)
    assert all(kind == "METHOD" for kind, _, _ in erp.writes)  # never a raw Custom DocPerm write
    assert ops(sessions, planned(erp, sessions, spec, objs)) == []  # second plan: all none


def test_permission_changed_between_plan_and_apply_is_a_conflict(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = budget_site()
    run_id = planned(erp, sessions, spec, [perm("Accounts User", read=1, write=1)])
    erp.docs["DocType"]["Budget"]["permissions"][0]["write"] = 1  # standard row changed (e.g. an ERPNext upgrade)
    with erp.client() as c:  # and someone customises the doctype, so the copy holds write = 1, not the planned 0
        c.call_write("frappe.core.page.permission_manager.permission_manager.add",
                     {"parent": "Budget", "role": "Other", "permlevel": 0}, precondition=None)  # fmt: skip
    writes = len(erp.writes)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert len(erp.writes) == writes and "flags differ" in ops(sessions, run_id)[0].error


def test_owner_only_row_makes_the_permission_write_need_a_human(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = budget_site()
    erp.docs["DocType"]["Budget"]["permissions"].append({**std("s3", "Clerk", read=1), "if_owner": 1})
    run_id = planned(erp, sessions, spec, [perm("Clerk", read=1, write=1)])
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert "owner-only" in ops(sessions, run_id)[0].error and erp.writes == []


# ---------------------------------------------------------------- revise_budget

BUDGET_KEY: dict[str, JsonValue] = {"company": "Testville", "cost_center": "Roads - TV", "docstatus": 1}


def budget_obj(amount: str) -> ImplementationObject:
    return obj("budget-roads", "Budget", BUDGET_KEY, {"budget_amount": amount})


def test_submitted_budget_amount_change_goes_through_revise_budget(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("Budget", "BUD-1", company="Testville", cost_center="Roads - TV", docstatus=1, budget_amount="1000")
    run_id = planned(erp, sessions, spec, [budget_obj("1500")])
    assert ops(sessions, run_id)[0].via == "erpnext.accounts.doctype.budget.budget.revise_budget"
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    budgets = erp.docs["Budget"]
    assert budgets["BUD-1"]["docstatus"] == 2 and budgets["BUD-1"]["budget_amount"] == "1000"
    assert budgets["BUD-1-1"]["docstatus"] == 1 and budgets["BUD-1-1"]["budget_amount"] == "1500"
    op = ops(sessions, run_id)[0]
    assert op.erp_name == "BUD-1-1" and op.before is not None and op.before["name"] == "BUD-1"
    with sessions() as s:
        assert s.get_one(IdMap, ("unit.localhost", "budget-roads")).erp_name == "BUD-1-1"
    assert ops(sessions, planned(erp, sessions, spec, [budget_obj("1500")])) == []


def test_revise_with_lost_response_resumes_without_a_second_revision(
    sessions: sessionmaker[Session], spec: Spec
) -> None:
    erp = FakeErp()
    erp.add("Budget", "BUD-1", company="Testville", cost_center="Roads - TV", docstatus=1, budget_amount="1000")
    run_id = planned(erp, sessions, spec, [budget_obj("1500")])
    erp.lose_response.add("METHOD")
    with pytest.raises(OutcomeUnknown):
        run_apply(erp, sessions, run_id, spec)
    assert erp.docs["Budget"]["BUD-1"]["docstatus"] == 2  # the revise landed
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    assert sorted(erp.docs["Budget"]) == ["BUD-1", "BUD-1-1"] and erp.docs["Budget"]["BUD-1-1"]["docstatus"] == 1


def test_budget_edited_after_the_plan_is_not_revised(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("Budget", "BUD-1", company="Testville", cost_center="Roads - TV", docstatus=1, budget_amount="1000")
    run_id = planned(erp, sessions, spec, [budget_obj("1500")])
    erp.edit("Budget", "BUD-1", action_if_annual_budget_exceeded="Stop")
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert erp.docs["Budget"]["BUD-1"]["docstatus"] == 1 and erp.writes == []


# ---------------------------------------------------------------- workflow child rows, DocType create


def test_workflow_update_keeps_columns_keel_does_not_manage(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    submit: dict[str, JsonValue] = {"state": "Draft", "action": "Submit", "next_state": "Pending", "allowed": "Clerk",
              "allow_self_approval": 1}  # fmt: skip
    t: dict[str, JsonValue] = {"state": "Pending", "action": "Approve", "next_state": "Approved", "allowed": "Manager"}
    erp.add("Workflow", "PO Approval", document_type="Purchase Order", transitions=[
        {**submit, "send_email": 0, "name": "row0"},
        {**t, "condition": "doc.grand_total <= 100", "send_email": 1, "name": "row1"}])  # fmt: skip
    transitions: list[JsonValue] = [submit, {**t, "condition": "doc.grand_total <= 500"}]
    want = obj("wf", "Workflow", {"document_type": "Purchase Order"}, {"transitions": transitions})
    run_id = planned(erp, sessions, spec, [want])
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    _, row = erp.docs["Workflow"]["PO Approval"]["transitions"]
    assert row["condition"] == "doc.grand_total <= 500" and row["send_email"] == 1 and row["name"] == "row1"


def test_doctype_create_is_applied_and_cannot_be_undone(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    fund = obj("dt-fund", "DocType", {"name": "Fund"}, {"custom": 1, "fields": [{"fieldname": "fund_name"}]})
    run_id = planned(erp, sessions, spec, [fund])
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED and "Fund" in erp.docs["DocType"]
    writes = len(erp.writes)
    with pytest.raises(NotReversible, match="DDL"):
        undo(erp, sessions, run_id)
    assert len(erp.writes) == writes and run_row(sessions, run_id).status is RunStatus.APPLIED


# ---------------------------------------------------------------- undo


def applied_run(erp: FakeErp, sessions: sessionmaker[Session], spec: Spec) -> Any:
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1)
    objs = [obj("cc-a", "Cost Center", {"cost_center_name": "A"}, {"is_group": 0}),
            obj("cc-b", "Cost Center", {"cost_center_name": "B"}, {"is_group": 0}),
            perm("Accounts User", read=1, write=1), perm("Clerk", read=1)]  # fmt: skip
    run_id = planned(erp, sessions, spec, objs)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    return run_id


def test_undo_restores_the_before_state(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = budget_site()
    run_id = applied_run(erp, sessions, spec)
    assert undo(erp, sessions, run_id) is RunStatus.UNDONE
    assert "COST-CENTER-00002" not in erp.docs["Cost Center"]  # created → deleted
    assert erp.docs["Cost Center"]["B - TV"]["is_group"] == 1  # updated → restored
    r = rows(erp)
    assert (r["Accounts User"]["read"], r["Accounts User"]["write"]) == (1, 0)  # back to the standard flags
    assert "Clerk" not in r  # the row Keel added is removed (a role cannot be deleted while a row names it)
    assert r["Accounts Manager"]["cancel"] == 1
    assert [o.state for o in ops(sessions, run_id)] == [OpState.UNDONE] * 4
    with sessions() as s:
        assert s.get(IdMap, ("unit.localhost", "cc-a")) is None
    assert undo(erp, sessions, run_id) is RunStatus.UNDONE  # idempotent
    with pytest.raises(RunNotResumable):
        run_apply(erp, sessions, run_id, spec)


def test_record_changed_after_apply_is_an_undo_conflict(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = budget_site()
    run_id = applied_run(erp, sessions, spec)
    erp.edit("Cost Center", "B - TV", disabled=1)  # someone works on after apply
    assert undo(erp, sessions, run_id) is RunStatus.NEEDS_HUMAN
    states = [o.state for o in ops(sessions, run_id)]
    assert states == [OpState.APPLIED, OpState.UNDO_CONFLICT, OpState.UNDONE, OpState.UNDONE]  # reverse order
    assert erp.docs["Cost Center"]["B - TV"]["is_group"] == 0 and erp.docs["Cost Center"]["B - TV"]["disabled"] == 1
    assert "undo step 2 cc-b" in run_row(sessions, run_id).reason
    with pytest.raises(RunNotResumable):
        undo(erp, sessions, run_id)


def test_crash_during_undo_resumes_without_a_second_write(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = budget_site()
    run_id = applied_run(erp, sessions, spec)

    def crash(k: str) -> None:
        if k == "cc-b":
            raise Crash(k)

    with pytest.raises(Crash):
        undo(erp, sessions, run_id, after_write=crash)
    assert ops(sessions, run_id)[1].state is OpState.UNDOING
    writes = len(erp.writes)
    assert undo(erp, sessions, run_id) is RunStatus.UNDONE
    assert [d for _, d, _ in erp.writes[writes:]] == ["Cost Center"]  # only cc-a's delete; cc-b not rewritten
    assert ops(sessions, run_id)[1].error == "recovered after an interrupted undo"


def test_undo_refuses_a_revised_budget_before_any_write(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    erp.add("Budget", "BUD-1", company="Testville", cost_center="Roads - TV", docstatus=1, budget_amount="1000")
    erp.add("Cost Center", "B - TV", cost_center_name="B", is_group=1)
    objs = [obj("cc-b", "Cost Center", {"cost_center_name": "B"}, {"is_group": 0}), budget_obj("1500")]
    run_id = planned(erp, sessions, spec, objs)
    run_apply(erp, sessions, run_id, spec)
    writes = len(erp.writes)
    with pytest.raises(NotReversible, match="budget-roads"):
        undo(erp, sessions, run_id)
    assert len(erp.writes) == writes and erp.docs["Cost Center"]["B - TV"]["is_group"] == 0


def test_only_an_applied_run_can_be_undone(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = FakeErp()
    run_id = planned(erp, sessions, spec, [obj("cc-a", "Cost Center", {"cost_center_name": "A"}, {"is_group": 0})])
    with pytest.raises(RunNotResumable, match="planned"):
        undo(erp, sessions, run_id)
