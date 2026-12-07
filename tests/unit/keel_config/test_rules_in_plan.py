"""Stage-1 plan rules (keel_erpnext.rules) as they act through compute_plan, plus create_only / if_absent / via."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from pydantic import JsonValue

from keel_config.plan import Action, compute_plan, render
from keel_erpnext.rules import REVISE_BUDGET
from keel_spec.models import ImplementationObject

RH = "sha256:" + "0" * 64


class Site:
    def __init__(self, records: dict[str, list[dict[str, Any]]]) -> None:
        self.records = records

    def find(self, doctype: str, natural_key: Mapping[str, JsonValue]) -> list[str]:
        return [
            r["name"] for r in self.records.get(doctype, []) if all(_match(r.get(k), v) for k, v in natural_key.items())
        ]

    def get(self, doctype: str, name: str) -> Mapping[str, Any]:
        return next(r for r in self.records[doctype] if r["name"] == name)

    def count(self, doctype: str, filters: Mapping[str, JsonValue]) -> int:
        return len(self.find(doctype, filters))


def _match(stored: Any, wanted: Any) -> bool:
    return stored in wanted if isinstance(wanted, list) else stored == wanted


def obj(
    keel_id: str, doctype: str, key: dict[str, JsonValue], fields: dict[str, JsonValue], **kw: Any
) -> ImplementationObject:
    return ImplementationObject(
        keel_id=keel_id, doctype=doctype, natural_key=key, fields=fields, realises=frozenset({"r"}), **kw
    )


def state(s: str, ds: str = "0") -> JsonValue:
    return {"state": s, "doc_status": ds, "allow_edit": "Purchase User"}


def tr(a: str, act: str, b: str, self_ok: int = 1) -> JsonValue:
    return {"state": a, "action": act, "next_state": b, "allowed": "Purchase User", "allow_self_approval": self_ok}


WF_KEY: dict[str, JsonValue] = {"document_type": "Purchase Order", "is_active": 1}
STATES_3: list[JsonValue] = [state("Draft"), state("Pending"), state("Approved", "1")]
TRANS_3: list[JsonValue] = [tr("Draft", "Submit for Approval", "Pending"), tr("Pending", "Approve", "Approved")]


def wf_site(po_states: list[str]) -> Site:
    return Site(
        {
            "Workflow": [{"name": "PO order", **WF_KEY, "modified": "m",
                          "states": [*STATES_3, state("Review")],
                          "transitions": [*TRANS_3, tr("Pending", "Review", "Review")]}],
            "Purchase Order": [{"name": f"PO-{i}", "workflow_state": s} for i, s in enumerate(po_states)],
        }
    )  # fmt: skip


def test_r1_removing_a_state_with_documents_is_refused() -> None:
    wf = obj("wf", "Workflow", WF_KEY, {"states": STATES_3, "transitions": TRANS_3})
    plan = compute_plan([wf], wf_site(["Review", "Review", "Draft"]), site="s", requirements_hash=RH)
    assert plan.blocked
    (u,) = plan.unsupported
    assert u.kind == "plan_rule" and "2 in 'Review'" in u.reason and "row 13" in u.evidence


def test_r1_removing_an_empty_state_is_allowed() -> None:
    wf = obj("wf", "Workflow", WF_KEY, {"states": STATES_3, "transitions": TRANS_3})
    plan = compute_plan([wf], wf_site(["Draft", "Approved"]), site="s", requirements_hash=RH)
    assert not plan.blocked and plan.items[0].action is Action.UPDATE


def test_r2_self_approval_off_on_submit_is_refused_even_on_create() -> None:
    bad = [tr("Draft", "Submit for Approval", "Pending", self_ok=0), tr("Pending", "Approve", "Approved", 0)]
    wf = obj("wf", "Workflow", WF_KEY, {"states": STATES_3, "transitions": bad})
    plan = compute_plan([wf], Site({}), site="s", requirements_hash=RH)
    (u,) = plan.unsupported
    assert u.kind == "plan_rule" and "Draft -> Submit for Approval" in u.reason and "row 6" in u.evidence
    ok = [tr("Draft", "Submit for Approval", "Pending", 1), tr("Pending", "Approve", "Approved", 0)]
    good = obj("wf", "Workflow", WF_KEY, {"states": STATES_3, "transitions": ok})
    assert not compute_plan([good], Site({}), site="s", requirements_hash=RH).blocked  # off on Approve is fine


BUDGET_KEY: dict[str, JsonValue] = {"cost_center": "HR - T", "docstatus": 1}


def budget_site(**stored: Any) -> Site:
    return Site({"Budget": [{"name": "BUDGET-7", **BUDGET_KEY, "modified": "m", **stored}]})


def test_r3_submitted_budget_amount_change_goes_through_revise_budget() -> None:
    b = obj("b", "Budget", BUDGET_KEY, {"budget_amount": "5500.00", "action_if_annual_budget_exceeded": "Stop"})
    plan = compute_plan([b], budget_site(budget_amount=5000.0, action_if_annual_budget_exceeded="Stop"), site="s",
                        requirements_hash=RH)  # fmt: skip
    assert plan.items[0].via == REVISE_BUDGET and not plan.blocked
    assert "via erpnext.accounts.doctype.budget.budget.revise_budget" in render(plan)


def test_r3_allow_on_submit_change_is_a_plain_update() -> None:
    b = obj("b", "Budget", BUDGET_KEY, {"budget_amount": "5000.00", "action_if_annual_budget_exceeded": "Warn"})
    plan = compute_plan([b], budget_site(budget_amount=5000.0, action_if_annual_budget_exceeded="Stop"), site="s",
                        requirements_hash=RH)  # fmt: skip
    assert plan.items[0].action is Action.UPDATE and plan.items[0].via is None


PERM_KEY: dict[str, JsonValue] = {"parent": "Budget", "role": "Auditor", "permlevel": 0, "if_owner": 0}
FLAGS = ("read", "write", "create", "submit", "cancel")


def perm(**on: int) -> dict[str, JsonValue]:
    return {f: on.get(f, 0) for f in FLAGS}


def test_r4_protected_role_never_widened() -> None:
    site = Site({"Custom DocPerm": [{"name": "p1", **PERM_KEY, **perm(read=1), "modified": "m"}]})
    widen = obj("p", "Custom DocPerm", PERM_KEY, perm(read=1, write=1))
    plan = compute_plan([widen], site, site="s", requirements_hash=RH, protected_roles=frozenset({"Auditor"}))
    (u,) = plan.unsupported
    assert u.kind == "plan_rule" and "write" in u.reason and "read" not in u.reason.split("grants it")[1]
    create = obj("p", "Custom DocPerm", PERM_KEY, perm(read=1))
    plan = compute_plan([create], Site({}), site="s", requirements_hash=RH, protected_roles=frozenset({"Auditor"}))
    assert plan.blocked


def test_r4_narrowing_a_protected_role_and_widening_an_ordinary_role_are_allowed() -> None:
    site = Site({"Custom DocPerm": [{"name": "p1", **PERM_KEY, **perm(read=1, write=1), "modified": "m"}]})
    narrow = obj("p", "Custom DocPerm", PERM_KEY, perm(read=1))
    assert not compute_plan(
        [narrow], site, site="s", requirements_hash=RH, protected_roles=frozenset({"Auditor"})
    ).blocked
    widen = obj("p", "Custom DocPerm", PERM_KEY, perm(read=1, write=1, submit=1))
    assert not compute_plan([widen], site, site="s", requirements_hash=RH).blocked


def test_if_absent_ignore_and_create_only() -> None:
    none_row = obj("p", "Custom DocPerm", PERM_KEY, perm(), if_absent="ignore")
    wf = obj("wf", "Workflow", WF_KEY, {"states": STATES_3, "transitions": TRANS_3}, create_only={"workflow_name": "X"})
    plan = compute_plan([none_row, wf], Site({}), site="s", requirements_hash=RH)
    assert plan.items[0].action is Action.NONE and plan.items[0].desired == {}
    assert plan.items[1].action is Action.CREATE and plan.items[1].desired["workflow_name"] == "X"
    assert "(absent, nothing to change)" in render(plan)
    # create_only is never compared: an existing workflow with another name is not "changed"
    site = Site({"Workflow": [{"name": "PO order", "workflow_name": "PO order", **WF_KEY, "states": STATES_3,
                               "transitions": TRANS_3, "modified": "m"}]})  # fmt: skip
    assert compute_plan([wf], site, site="s", requirements_hash=RH).items[0].action is Action.NONE


def test_render_child_tables_without_row_metadata() -> None:
    stored: list[dict[str, Any]] = [
        {"name": "g8c", "owner": "Administrator", "idx": 1, **cast(dict[str, Any], state("Draft"))}
    ]
    site = Site(
        {"Workflow": [{"name": "PO order", **WF_KEY, "states": stored, "transitions": TRANS_3, "modified": "m"}]}
    )
    wf = obj("wf", "Workflow", WF_KEY, {"states": STATES_3, "transitions": TRANS_3})
    text = render(compute_plan([wf], site, site="s", requirements_hash=RH))
    assert "states: [{'allow_edit': 'Purchase User', 'doc_status': '0', 'state': 'Draft'}] ->" in text
    assert "owner" not in text and "g8c" not in text
