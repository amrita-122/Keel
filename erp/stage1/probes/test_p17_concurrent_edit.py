"""P17 / checklist row 17 (and the row-3 re-check on Workflow and Budget): two sessions saving the same record."""

from collections.abc import Iterator
from contextlib import closing
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import connect, record

OBS: dict[str, Any] = {}
FIELD = "action_if_accumulated_monthly_budget_exceeded_on_po"


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P17",
        17,
        "How a concurrent edit behaves (two sessions saving the same workflow).",
        "Workflow and submitted Budget behave like P03: a save that sends the `modified` it read is rejected "
        "(417 TimestampMismatchError) once the other session has saved; a save without `modified` silently "
        "overwrites the other session (last write wins). Two approvers acting on one PO: the second gets 417 "
        "'Not a valid Workflow Action' (apply_workflow reloads the document).",
        OBS,
        admin,
    )


def _with_cond(transitions: list[dict[str, Any]], cond: str) -> list[dict[str, Any]]:
    out = [dict(t) for t in transitions]
    for t in out:
        if t["action"] == "Approve" and t["allowed"] == "Purchase Manager":
            t["condition"] = cond
    return out


def test_workflow_two_sessions(admin, clone) -> None:
    snap = po.workflow_snapshot(admin)
    with closing(connect(site=clone)) as b:
        a1, b1 = po.get(admin, "Workflow", po.WORKFLOW), po.get(b, "Workflow", po.WORKFLOW)
        try:
            ra = po.result(
                admin.put(
                    f"/api/resource/Workflow/{po.WORKFLOW}",
                    json={
                        "transitions": _with_cond(a1["transitions"], "doc.grand_total < 4000"),
                        "modified": a1["modified"],
                    },
                )
            )
            rb = po.result(
                b.put(
                    f"/api/resource/Workflow/{po.WORKFLOW}",
                    json={
                        "transitions": _with_cond(b1["transitions"], "doc.grand_total < 3000"),
                        "modified": b1["modified"],
                    },
                )
            )
            kept = [t.get("condition") for t in po.get(admin, "Workflow", po.WORKFLOW)["transitions"]][1]
            rb2 = po.result(
                b.put(
                    f"/api/resource/Workflow/{po.WORKFLOW}",
                    json={"transitions": _with_cond(b1["transitions"], "doc.grand_total < 3000")},
                )
            )
            final = [t.get("condition") for t in po.get(admin, "Workflow", po.WORKFLOW)["transitions"]][1]
        finally:
            po.workflow_restore(admin, snap)
    assert ra.ok and (rb.status, rb.exc) == (417, "TimestampMismatchError") and kept == "doc.grand_total < 4000"
    assert rb2.ok and final == "doc.grand_total < 3000"
    OBS["workflow"] = {
        "A_with_modified": ra.status,
        "B_stale_modified": [rb.status, rb.exc],
        "after_B_refused": kept,
        "B_without_modified": rb2.status,
        "final (A's edit lost)": final,
    }


def test_budget_two_sessions(admin, clone) -> None:
    name = po.budget_for(admin, "Sales - TOH")
    old = po.get(admin, "Budget", name)[FIELD]
    with closing(connect(site=clone)) as b:
        a1, b1 = po.get(admin, "Budget", name), po.get(b, "Budget", name)
        try:
            ra = po.result(admin.put(f"/api/resource/Budget/{name}", json={FIELD: "Stop", "modified": a1["modified"]}))
            rb = po.result(b.put(f"/api/resource/Budget/{name}", json={FIELD: "Ignore", "modified": b1["modified"]}))
            rb2 = po.result(b.put(f"/api/resource/Budget/{name}", json={FIELD: "Ignore"}))
            final = po.get(admin, "Budget", name)[FIELD]
        finally:
            po.result(admin.put(f"/api/resource/Budget/{name}", json={FIELD: old}))
    assert ra.ok and (rb.status, rb.exc) == (417, "TimestampMismatchError") and rb2.ok and final == "Ignore"
    OBS["budget"] = {"A": ra.status, "B_stale": [rb.status, rb.exc], "B_without_modified": rb2.status, "final": final}


def test_two_approvers_one_po(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    name = po.pending_po(u["requester"], admin, item, sup, 3000)
    first = po.act(u["head"], admin, name, "Approve")
    second = po.act(u["head"], admin, name, "Reject")
    assert first.ok and (second.status, second.exc) == (417, "WorkflowTransitionError")
    assert po.state(admin, name)[:2] == ("Approved", 1)
    OBS["approve_then_reject"] = [first.status, second.status, second.exc]
