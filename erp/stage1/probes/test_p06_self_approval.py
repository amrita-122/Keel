"""P06 / checklist row 6 / scenario S3: who can approve a PO they should not, on a fresh clone of live Harrison.

Live config (config log rows 40-42): Draft -Submit for Approval (Purchase User)-> Pending -Approve-> Approved,
Purchase Manager if grand_total < 5000, Accounts Manager if >= 5000. Both approvers also hold Purchase User, so
they can create POs. allow_self_approval = 1 on every transition (default).

Frappe 16.55.1 source, frappe/model/workflow.py: the owner check `has_approval_access` (line 307: Administrator, or
the flag, or user != doc.owner) runs only inside apply_workflow. validate_workflow (on every save) checks role and
condition of a state change but not ownership, and a plain submit sets the state itself (set_workflow_state_on_action).
The tests below show what that means over REST.
"""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

HR = "Human Resource - TOH"  # live budget 5000 on 5201, Stop on PO (D-14 fix)
OBS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P06",
        6,
        "Whether a workflow transition can forbid self-approval (and who else can approve what they should not).",
        ANSWER,
        OBS,
        admin,
    )


ANSWER = (
    "allow_self_approval=0 on Approve/Reject makes apply_workflow refuse the PO's creator ('Self approval is not "
    "allowed'), including when someone else submitted it. It must stay 1 on Submit for Approval, or creators "
    "cannot submit. Live has 1 everywhere, so an approver can approve their own PO. The flag does not cover other "
    "write paths: any user with Purchase Order submit permission (Purchase User, so every Harrison user) can "
    "submit a Draft or Pending PO directly (frappe.client.submit or PUT docstatus=1); ERPNext sets it to Approved "
    "with no approver, no tier check and no Workflow comment. An owner-approver can also PUT workflow_state="
    "Approved (state Approved, docstatus 0). Budget Stop still applies on the direct submit. After approval, "
    "Accounts Manager can raise the amount through Update Items without re-approval."
)


@pytest.fixture
def flags_off(admin: httpx.Client) -> Iterator[list[tuple[str, str, int]]]:
    saved = po.set_self_approval(admin, {"Approve": 0, "Reject": 0})
    yield saved
    po.set_self_approval(admin, {"Approve": 1, "Reject": 1, "Submit for Approval": 1})


def test_live_config_lets_requester_not_approve_but_approver_self_approve(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    flags = [t["allow_self_approval"] for t in po.get(admin, "Workflow", po.WORKFLOW)["transitions"]]
    assert flags == [1, 1, 1, 1, 1]
    name = po.pending_po(u["requester"], admin, item, sup, 3000)
    r = po.act(u["requester"], admin, name, "Approve")
    assert (r.status, r.exc) == (417, "WorkflowTransitionError") and r.messages == ["Not a valid Workflow Action"]
    own = po.pending_po(u["head"], admin, item, sup, 3000)
    r2 = po.act(u["head"], admin, own, "Approve")
    assert r2.ok and po.state(admin, own) == ("Approved", 1, 3000.0)
    OBS["live_flags"] = flags
    OBS["requester_approves_own"] = [r.status, r.exc, r.messages]
    OBS["head_approves_own_3000_live_flags"] = [r2.status, po.state(admin, own)]


def test_flag_off_everywhere_blocks_creator_from_submitting(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    po.set_self_approval(admin, {"Submit for Approval": 0, "Approve": 0, "Reject": 0})
    try:
        name = po.create_po(u["requester"], item, sup, 3000)["name"]
        r = po.act(u["requester"], admin, name, "Submit for Approval")
    finally:
        po.set_self_approval(admin, {"Submit for Approval": 1, "Approve": 1, "Reject": 1})
    assert (r.status, r.exc, r.messages) == (417, "ValidationError", ["Self approval is not allowed"])
    OBS["flag_0_on_submit_transition"] = [r.status, r.exc, r.messages]


def test_flag_off_on_approve_refuses_creator(admin, cfg_users, flags_off) -> None:
    u, item, sup = cfg_users
    assert [f for s, a, f in flags_off] == [1, 0, 0, 0, 0]
    out: dict[str, Any] = {}
    own = po.pending_po(u["head"], admin, item, sup, 3000)
    for action in ("Approve", "Reject"):
        r = po.act(u["head"], admin, own, action)
        assert (r.status, r.exc, r.messages) == (417, "ValidationError", ["Self approval is not allowed"])
        out[f"head_{action}_own_3000"] = [r.status, r.messages]
    big = po.pending_po(u["finance"], admin, item, sup, 7000)
    r = po.act(u["finance"], admin, big, "Approve")
    assert r.messages == ["Self approval is not allowed"] and po.state(admin, big)[0] == "Pending"
    out["finance_approve_own_7000"] = [r.status, r.messages]
    # owner = creator, not the person who submitted it for approval
    by_head = po.create_po(u["head"], item, sup, 3000)["name"]
    assert po.act(u["requester"], admin, by_head, "Submit for Approval").ok
    r = po.act(u["head"], admin, by_head, "Approve")
    assert r.messages == ["Self approval is not allowed"]
    out["head_approve_own_PO_submitted_by_requester"] = [r.status, r.messages]
    # someone else's PO is still fine
    other = po.pending_po(u["requester"], admin, item, sup, 3000)
    r = po.act(u["head"], admin, other, "Approve")
    assert r.ok and po.state(admin, other)[:2] == ("Approved", 1)
    out["head_approve_requester_3000"] = r.status
    # bulk approval (list view) goes through run_workflow_transition too
    el0 = po.count(admin, "Error Log")
    rb = po.result(
        u["head"].post(
            "/api/method/frappe.model.workflow.bulk_workflow_approval",
            json={"docnames": f'["{own}"]', "doctype": "Purchase Order", "action": "Approve"},
        )
    )
    assert rb.ok and po.state(admin, own)[0] == "Pending"
    out["head_bulk_approve_own"] = {
        "http": rb.status,
        "state_after": po.state(admin, own),
        "messages": rb.messages,
        "error_log_rows_added": po.count(admin, "Error Log") - el0,
    }
    OBS["flag_0_on_approve_reject"] = {"flags": flags_off, **out}


def test_direct_submit_skips_the_workflow(admin, cfg_users, flags_off) -> None:
    u, item, sup = cfg_users
    out: dict[str, Any] = {}
    draft = po.create_po(u["requester"], item, sup, 9000)["name"]
    r = po.submit_direct(u["requester"], admin, draft)
    assert r.ok and po.state(admin, draft) == ("Approved", 1, 9000.0)
    assert po.workflow_comments(admin, draft) == []
    out["requester_client_submit_own_9000_draft"] = [r.status, po.state(admin, draft), "workflow comments: 0"]
    d2 = po.create_po(u["requester"], item, sup, 9000)["name"]
    r = po.result(u["requester"].put(f"/api/resource/Purchase Order/{d2}", json={"docstatus": 1}))
    assert r.ok and po.state(admin, d2)[:2] == ("Approved", 1)
    out["requester_PUT_docstatus_1_own_draft"] = [r.status, po.state(admin, d2)]
    d3 = po.create_po(u["requester"], item, sup, 9000)["name"]
    r = po.result(u["requester"].put(f"/api/resource/Purchase Order/{d3}", json={"workflow_state": "Approved"}))
    assert (r.status, r.exc) == (417, "WorkflowPermissionError") and po.state(admin, d3)[0] == "Draft"
    out["requester_PUT_workflow_state_Approved"] = [r.status, r.exc, r.messages]
    pend = po.pending_po(u["requester"], admin, item, sup, 9000)
    r = po.submit_direct(u["head"], admin, pend)
    assert r.ok and po.state(admin, pend)[:2] == ("Approved", 1)
    out["head_client_submit_requester_9000_pending_tier_bypass"] = [r.status, po.state(admin, pend)]
    own = po.pending_po(u["head"], admin, item, sup, 3000)
    r = po.result(u["head"].put(f"/api/resource/Purchase Order/{own}", json={"workflow_state": "Approved"}))
    assert r.ok and po.state(admin, own) == ("Approved", 0, 3000.0)
    out["head_PUT_workflow_state_Approved_own_pending_flag_0"] = [r.status, po.state(admin, own)]
    over = po.pending_po(u["requester"], admin, item, sup, 6000, cc=HR)
    r = po.submit_direct(u["requester"], admin, over)
    assert r.exc == "BudgetError" and po.state(admin, over)[:2] == ("Pending", 0)
    out["requester_client_submit_6000_vs_HR_budget_5000"] = [r.status, r.exc]
    OBS["direct_submit_bypass"] = out


def test_amount_raised_after_approval(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    name = po.pending_po(u["requester"], admin, item, sup, 3000)
    assert po.act(u["head"], admin, name, "Approve").ok
    row = po.get(admin, "Purchase Order", name)["items"][0]

    def update(c: httpx.Client, rate: float) -> po.Result:
        trans = [
            {
                "docname": row["name"],
                "item_code": row["item_code"],
                "qty": 1,
                "rate": rate,
                "conversion_factor": 1,
                "uom": "Nos",
                "schedule_date": po.DUE,
            }
        ]
        return po.result(
            c.post(
                "/api/method/erpnext.controllers.accounts_controller.update_child_qty_rate",
                json={
                    "parent_doctype": "Purchase Order",
                    "trans_items": json.dumps(trans),
                    "parent_doctype_name": name,
                    "child_docname": "items",
                },
            )
        )

    out: dict[str, Any] = {}
    for who in ("requester", "head"):
        r = update(u[who], 9000)
        assert (r.status, r.exc) == (417, "ValidationError") and "not allowed to update" in r.messages[0]
        out[f"{who}_raises_to_9000"] = [r.status, r.messages]
    r = update(u["finance"], 9000)
    assert r.ok and po.state(admin, name) == ("Approved", 1, 9000.0)
    out["finance_raises_head_approved_3000_to_9000"] = [
        r.status,
        po.state(admin, name),
        f"workflow comments: {po.workflow_comments(admin, name)}",
    ]
    OBS["update_items_after_approval"] = out
