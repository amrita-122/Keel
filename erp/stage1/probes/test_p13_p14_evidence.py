"""P13 / P14 / checklist rows 13 and 14 on a fresh clone of live Harrison.

Row 14: for each evidence state, what ERPNext stores about the PO (state, Version, Workflow comments, Workflow Action,
Error Log), and whether two states can be told apart from stored data alone. Row 13: how transitions are triggered
over REST (see also P06), and what happens to POs left in a state that is removed from the workflow.
Every test that edits the workflow restores it from a row-id-free snapshot and checks the restore.
"""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

HR = "Human Resource - TOH"
OBS13: dict[str, Any] = {}
OBS14: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P14",
        14,
        "For each of the five evidence states, where ERPNext records it, and whether they can be told apart.",
        ANSWER14,
        OBS14,
        admin,
    )
    record(
        "P13",
        13,
        "How workflow transitions are triggered over the API, and what happens to documents in a removed state.",
        ANSWER13,
        OBS13,
        admin,
    )


ANSWER14 = (
    "Told apart natively: never submitted (Draft, no Version, no Workflow comment), awaiting approval (Pending, "
    "Version Draft->Pending, Workflow comment 'Pending'), rejected (Rejected state, Version and Workflow comment "
    "by the approver). NOT told apart: budget-blocked is identical to awaiting approval, and a technical failure "
    "(500 from a failing transition condition) is identical to never submitted. No Error Log row in either "
    "case, so the brief §9 assumption that a technical failure leaves an Error Log entry linked to the document "
    "does not hold for this failure. Only the HTTP response distinguishes them."
)
ANSWER13 = (
    "Transitions over REST: frappe.model.workflow.apply_workflow (doc JSON + action) and bulk_workflow_approval; "
    "a plain save/submit can also move the state (P06). Removing a state that documents are in is accepted "
    "(Workflow save 200, no warning). Those documents keep the old state, get no transitions, and every save, "
    "edit or submit fails with '<state> is not a valid Workflow State', even for Administrator, until the "
    "state is restored."
)


def test_five_evidence_states(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    t: dict[str, Any] = {}
    t["never_submitted"] = po.trace(admin, po.create_po(u["requester"], item, sup, 1000)["name"])
    t["awaiting_approval"] = po.trace(admin, po.pending_po(u["requester"], admin, item, sup, 1000))
    rej = po.pending_po(u["requester"], admin, item, sup, 1000)
    assert po.act(u["head"], admin, rej, "Reject").ok
    t["rejected"] = po.trace(admin, rej)
    blocked = po.pending_po(u["requester"], admin, item, sup, 6000, cc=HR)
    el0 = po.count(admin, "Error Log")
    r = po.act(u["finance"], admin, blocked, "Approve")
    assert (r.status, r.exc) == (417, "BudgetError")
    t["budget_blocked"] = {
        **po.trace(admin, blocked),
        "http": [r.status, r.exc],
        "error_log_added": po.count(admin, "Error Log") - el0,
    }
    snap = po.workflow_snapshot(admin)
    broken = po.get(admin, "Workflow", po.WORKFLOW)["transitions"]
    for row in broken:
        if row["action"] == "Approve" and row["allowed"] == "Purchase Manager":
            row["condition"] = "doc.grand_total < 5000 and (1/0)"
    try:
        assert admin.put(f"/api/resource/Workflow/{po.WORKFLOW}", json={"transitions": broken}).status_code == 200
        tf = po.create_po(u["requester"], item, sup, 1000)["name"]
        el0 = po.count(admin, "Error Log")
        r = po.act(u["requester"], admin, tf, "Submit for Approval")
        el_added = po.count(admin, "Error Log") - el0
    finally:
        po.workflow_restore(admin, snap)
    assert (r.status, r.exc) == (500, "ZeroDivisionError")
    t["technical_failure"] = {
        **po.trace(admin, tf),
        "how": "Approve condition raises; Submit for Approval fails",
        "http": [r.status, r.exc],
        "error_log_added": el_added,
    }

    def stored(k: str) -> dict[str, Any]:
        d = {
            f: v
            for f, v in t[k].items()
            if f in ("po", "versions", "workflow_comments", "workflow_actions", "error_log_rows")
        }
        d["po"] = d["po"][:2]
        d["versions"] = [c for _, c in d["versions"]]
        d["workflow_comments"] = [c for c, _ in d["workflow_comments"]]
        return d

    assert stored("budget_blocked") == stored("awaiting_approval")
    assert stored("technical_failure") == stored("never_submitted")
    assert t["budget_blocked"]["error_log_added"] == 0 and t["technical_failure"]["error_log_added"] == 0
    distinct = ["never_submitted", "awaiting_approval", "rejected"]
    assert len({repr(stored(k)) for k in distinct}) == 3
    OBS14.update(t)
    OBS14["identical_in_stored_data"] = [
        ["budget_blocked", "awaiting_approval"],
        ["technical_failure", "never_submitted"],
    ]


def test_removed_state_strands_documents(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    rej = po.pending_po(u["requester"], admin, item, sup, 1000)
    assert po.act(u["head"], admin, rej, "Reject").ok
    snap = po.workflow_snapshot(admin)
    out: dict[str, Any] = {}
    try:
        cut = {
            "states": [s for s in snap["states"] if s["state"] != "Rejected"],
            "transitions": [x for x in snap["transitions"] if x["next_state"] != "Rejected"],
        }
        r = po.result(admin.put(f"/api/resource/Workflow/{po.WORKFLOW}", json=cut))
        assert r.ok and r.messages == []
        out["workflow_save_without_Rejected"] = [r.status, r.messages]
        assert po.state(admin, rej)[0] == "Rejected"
        for who, c in (("requester", u["requester"]), ("Administrator", admin)):
            e = po.result(c.put(f"/api/resource/Purchase Order/{rej}", json={"remarks": "probe edit"}))
            assert e.status == 417 and any("Rejected is not a valid Workflow State" in m for m in e.messages)
            out[f"{who}_edits_stranded_PO"] = [e.status, e.exc]
        tr = po.result(
            u["requester"].post(
                "/api/method/frappe.model.workflow.get_transitions",
                json={"doc": po.json.dumps(po.get(admin, "Purchase Order", rej))},
            )
        )
        out["transitions_for_stranded_PO"] = tr.data if tr.data is not None else []
    finally:
        po.workflow_restore(admin, snap)
    e = po.result(u["requester"].put(f"/api/resource/Purchase Order/{rej}", json={"remarks": "after restore"}))
    out["edit_after_restore"] = [e.status, e.exc]
    OBS13["remove_Rejected_with_a_rejected_PO"] = out
    OBS13["transition_paths"] = "apply_workflow, bulk_workflow_approval, plain submit/PUT docstatus (see P06.json)"
