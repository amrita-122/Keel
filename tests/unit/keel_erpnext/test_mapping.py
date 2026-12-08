"""keel_erpnext.mapping: requirements → ERPNext objects. Synthetic requirements written for these tests."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from keel_erpnext.mapping import map_requirements
from keel_spec import ORGANIZATION_ID, load_spec
from keel_spec.models import (
    Account,
    Action,
    ApprovalRule,
    ApprovalTier,
    ApproverScope,
    Budget,
    CheckedAt,
    Department,
    FiscalYear,
    Fund,
    Organization,
    OverrunAction,
    PurchasingDocument,
    Requirements,
    Role,
    RootType,
)

EXAMPLE = Path(__file__).resolve().parents[3] / "packages" / "keel_spec" / "examples" / "example-village.yaml"
ALL_STAGES = frozenset(CheckedAt)


def budget(id_: str = "budget-roads", **kw: Any) -> Budget:
    base: dict[str, Any] = {
        "id": id_,
        "fiscal_year": "fy-2026",
        "department": "dept-roads",
        "account": "acct-salt",
        "amount": Decimal("64000"),
        "annual_overrun": OverrunAction.STOP,
        "monthly_overrun": OverrunAction.WARN,
        "checked_at": ALL_STAGES,
    }
    return Budget(**{**base, **kw})


def reqs(*budgets: Budget, accounts: tuple[Account, ...] | None = None, **kw: Any) -> Requirements:
    return Requirements(
        organization=Organization(name="Testville", abbreviation="TV", country="Canada", currency="CAD"),
        fiscal_years=(FiscalYear(id="fy-2026", start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31)),),
        accounts=accounts
        if accounts is not None
        else (
            Account(id="acct-ops", number="5600", name="Operations", root_type=RootType.EXPENSE, is_group=True),
            Account(id="acct-salt", number="5610", name="Road salt", root_type=RootType.EXPENSE, parent="acct-ops"),
        ),
        departments=(Department(id="dept-roads", code="42", name="Roads"),),
        funds=(Fund(id="fund-general", code="01", name="General Fund"),),
        budgets=budgets,
        **kw,
    )


def by_id(r: Requirements) -> dict[str, Any]:
    return {o.keel_id: o for o in map_requirements(r).objects}


def test_dependency_order_and_names() -> None:
    m = map_requirements(reqs(budget()))
    assert [(o.keel_id, o.doctype) for o in m.objects] == [
        ("erp-company", "Company"),
        ("fy-2026", "Fiscal Year"),
        ("acct-ops", "Account"),
        ("acct-salt", "Account"),
        ("dept-roads", "Cost Center"),
        ("erp-fund-doctype", "DocType"),
        ("erp-fund-dimension", "Accounting Dimension"),
        ("fund-general", "Fund"),
        ("budget-roads", "Budget"),
        ("erp-track-fiscal-year", "Property Setter"),
        ("erp-track-cost-center", "Property Setter"),
    ]
    o = {x.keel_id: x for x in m.objects}
    assert o["erp-company"].realises == {ORGANIZATION_ID}
    assert o["erp-company"].fields["chart_of_accounts"] == "Standard with Numbers"
    assert o["fy-2026"].natural_key == {"year": "2026"}
    assert o["acct-ops"].fields["parent_account"] == "5000 - Expenses - TV"  # chart root for a top-level account
    assert o["acct-salt"].fields["parent_account"] == "5600 - Operations - TV"
    assert o["acct-salt"].fields["root_type"] == "Expense" and o["acct-salt"].fields["is_group"] == 0
    assert o["dept-roads"].fields == {"is_group": 0, "parent_cost_center": "Testville - TV"}
    assert "42" not in str(o["dept-roads"].model_dump())  # department code is not written (no renamed records)
    assert o["budget-roads"].natural_key == {
        "company": "Testville",
        "budget_against": "Cost Center",
        "cost_center": "Roads - TV",
        "account": "5610 - Road salt - TV",
        "from_fiscal_year": "2026",
        "to_fiscal_year": "2026",
        "docstatus": 1,
    }
    assert m.unsupported == ()


def test_children_ordered_after_parents_whatever_the_input_order() -> None:
    accounts = (
        Account(id="a-leaf", number="5612", name="Leaf", root_type=RootType.EXPENSE, parent="z-mid"),
        Account(id="z-mid", number="5611", name="Mid", root_type=RootType.EXPENSE, is_group=True, parent="m-top"),
        Account(id="m-top", number="5600", name="Top", root_type=RootType.EXPENSE, is_group=True),
    )
    ids = [o.keel_id for o in map_requirements(reqs(accounts=accounts)).objects if o.doctype == "Account"]
    assert ids == ["m-top", "z-mid", "a-leaf"]


def test_budget_fields_per_stage() -> None:
    f = by_id(reqs(budget()))["budget-roads"].fields
    assert f["budget_amount"] == 64000 and isinstance(f["budget_amount"], int)  # a number: ERPNext compares it
    assert f["applicable_on_material_request"] == 1 and f["applicable_on_purchase_order"] == 1
    assert f["action_if_annual_budget_exceeded_on_po"] == "Stop"
    assert f["action_if_accumulated_monthly_budget_exceeded_on_po"] == "Warn"
    assert f["action_if_annual_budget_exceeded"] == "Stop"

    only_actual = by_id(reqs(budget(checked_at=frozenset({CheckedAt.ACTUAL_EXPENSE}))))["budget-roads"].fields
    assert only_actual["applicable_on_purchase_order"] == 0 and only_actual["applicable_on_material_request"] == 0
    assert "action_if_annual_budget_exceeded_on_po" not in only_actual  # unchecked stage: actions left alone


def test_budget_with_department_and_fund_is_refused_not_guessed() -> None:
    m = map_requirements(reqs(budget(fund="fund-general")))
    assert "budget-roads" not in {o.keel_id for o in m.objects}
    (u,) = m.unsupported
    assert (u.requirement_id, u.kind) == ("budget-roads", "erpnext_cannot")
    assert "P23" in u.evidence and "department and a fund" in u.reason


@pytest.mark.parametrize(
    "stages",
    [
        {CheckedAt.MATERIAL_REQUEST, CheckedAt.ACTUAL_EXPENSE},
        {CheckedAt.MATERIAL_REQUEST, CheckedAt.PURCHASE_ORDER},
        {CheckedAt.PURCHASE_ORDER},
    ],
)
def test_stage_combinations_erpnext_rejects_are_refused(stages: set[CheckedAt]) -> None:
    m = map_requirements(reqs(budget(checked_at=frozenset(stages))))
    (u,) = m.unsupported
    assert u.requirement_id == "budget-roads" and "row 15" in u.evidence


def test_account_on_a_chart_root_number_is_refused_with_its_children_and_budgets() -> None:
    accounts = (
        Account(id="acct-ops", number="5000", name="Operations", root_type=RootType.EXPENSE, is_group=True),
        Account(id="acct-salt", number="5610", name="Road salt", root_type=RootType.EXPENSE, parent="acct-ops"),
    )
    m = map_requirements(reqs(budget(), accounts=accounts))
    assert {u.requirement_id for u in m.unsupported} == {"acct-ops", "acct-salt", "budget-roads"}
    assert not {"acct-ops", "acct-salt", "budget-roads"} & {o.keel_id for o in m.objects}


def test_no_funds_means_no_fund_doctype_objects() -> None:
    r = reqs(budget()).model_copy(update={"funds": ()})
    assert not {"erp-fund-doctype", "erp-fund-dimension"} & set(by_id(r))


def test_deterministic_and_every_requirement_accounted_for() -> None:
    spec = load_spec(EXAMPLE)
    a, b = map_requirements(spec.requirements), map_requirements(spec.requirements)
    assert a == b
    realised: set[str] = set[str]().union(*(o.realises for o in a.objects))
    reported = {u.requirement_id for u in a.unsupported}
    assert set(spec.requirements.ids()) == realised | reported  # nothing silently dropped


# ---------------------------------------------------------------- 2.4b: roles, permissions, workflow, track changes

REQUESTER = Role(
    id="role-clerk",
    name="Town Clerk",
    may={PurchasingDocument.PURCHASE_ORDER: frozenset({Action.READ, Action.CREATE, Action.WRITE})},
)
HEAD = Role(
    id="role-head",
    name="Department Head",
    may={PurchasingDocument.PURCHASE_ORDER: frozenset({Action.READ, Action.WRITE, Action.SUBMIT})},
)
TREASURER = Role(
    id="role-treasurer", name="Treasurer", may={PurchasingDocument.PURCHASE_ORDER: frozenset({Action.READ})}
)


def rule(**kw: Any) -> ApprovalRule:
    base: dict[str, Any] = {
        "id": "rule-po",
        "document": PurchasingDocument.PURCHASE_ORDER,
        "amount_includes_tax": True,
        "tiers": (
            ApprovalTier(up_to=Decimal("2500"), approver_roles=frozenset({"role-head"})),
            ApprovalTier(up_to=None, approver_roles=frozenset({"role-treasurer"})),
        ),
        "self_approval_allowed": False,
        "higher_tier_may_approve": False,
    }
    return ApprovalRule(**{**base, **kw})


def wf_reqs(r: ApprovalRule | None = None, roles: tuple[Role, ...] = (REQUESTER, HEAD, TREASURER)) -> Requirements:
    return reqs(roles=roles, approval_rules=(r or rule(),))


def test_order_roles_before_budgets_then_workflow_permissions_tracking() -> None:
    kinds = [o.doctype for o in map_requirements(reqs(budget(), roles=(HEAD,), approval_rules=())).objects]
    assert kinds.index("Role") < kinds.index("Budget") < kinds.index("Custom DocPerm") < kinds.index("Property Setter")
    w = [o.doctype for o in map_requirements(wf_reqs()).objects]
    assert w.index("Workflow State") < w.index("Workflow") < w.index("Custom DocPerm")
    assert max(i for i, d in enumerate(w) if d == "Role") < w.index("Workflow")


def test_permissions_one_row_per_role_and_doctype() -> None:
    perms = [o for o in map_requirements(wf_reqs()).objects if o.doctype == "Custom DocPerm"]
    assert len(perms) == 3 * 5
    clerk_po = next(o for o in perms if o.natural_key == {"parent": "Purchase Order", "role": "Town Clerk",
                                                          "permlevel": 0, "if_owner": 0})  # fmt: skip
    assert clerk_po.fields == {"read": 1, "write": 1, "create": 1, "submit": 0, "cancel": 0}
    assert clerk_po.if_absent == "create"
    clerk_budget = next(
        o for o in perms if o.natural_key["parent"] == "Budget" and o.natural_key["role"] == "Town Clerk"
    )
    assert clerk_budget.fields == dict.fromkeys(("read", "write", "create", "submit", "cancel"), 0)
    assert clerk_budget.if_absent == "ignore"  # no access: nothing to create, but an existing row is narrowed


def test_workflow_tiers_without_higher_tier_approval() -> None:
    wf = by_id(wf_reqs())["erp-workflow-rule-po"]
    assert wf.natural_key == {"document_type": "Purchase Order", "is_active": 1}
    assert wf.create_only == {"workflow_name": "Purchase Order Approval", "workflow_state_field": "workflow_state"}
    t = [
        (x["state"], x["action"], x["allowed"], x["condition"], x["allow_self_approval"])
        for x in wf.fields["transitions"]
    ]
    assert t == [
        ("Draft", "Submit for Approval", "Town Clerk", None, 1),  # always 1 on submit (stage-1 row 6)
        ("Pending", "Approve", "Department Head", "doc.grand_total <= 2500.00", 0),
        ("Pending", "Approve", "Treasurer", "doc.grand_total > 2500.00", 0),
        ("Pending", "Reject", "Department Head", "doc.grand_total <= 2500.00", 0),
        ("Pending", "Reject", "Treasurer", "doc.grand_total > 2500.00", 0),
    ]
    assert [(s["state"], s["doc_status"], s["allow_edit"]) for s in wf.fields["states"]] == [
        ("Draft", "0", "Town Clerk"),
        ("Pending", "0", "Department Head"),
        ("Approved", "1", "Treasurer"),
        ("Rejected", "0", "Department Head"),
    ]


def test_workflow_higher_tier_may_approve_and_net_total() -> None:
    wf = by_id(wf_reqs(rule(higher_tier_may_approve=True, amount_includes_tax=False, self_approval_allowed=True)))
    t = [(x["action"], x["allowed"], x["condition"], x["allow_self_approval"])
         for x in wf["erp-workflow-rule-po"].fields["transitions"] if x["action"] == "Approve"]  # fmt: skip
    assert t == [("Approve", "Department Head", "doc.net_total <= 2500.00", 1), ("Approve", "Treasurer", None, 1)]


def test_workflow_reports_missing_approver_rights_and_own_department_without_blocking() -> None:
    tiers = (
        ApprovalTier(
            up_to=None, approver_roles=frozenset({"role-treasurer"}), approver_scope=ApproverScope.OWN_DEPARTMENT
        ),
    )
    m = map_requirements(wf_reqs(rule(tiers=tiers)))
    notes = [u for u in m.unsupported if u.requirement_id == "rule-po"]
    assert {u.kind for u in notes} == {"reported"} and not any(u.blocking for u in m.unsupported)
    text = " ".join(u.reason for u in notes)
    assert "Treasurer lacks submit, write on Purchase Order" in text and "own department" in text


def test_workflow_without_any_requester_is_a_spec_gap() -> None:
    m = map_requirements(wf_reqs(roles=(HEAD, TREASURER)))
    assert [(u.requirement_id, u.kind) for u in m.unsupported if u.blocking] == [("rule-po", "spec_gap")]
    assert not [o for o in m.objects if o.doctype == "Workflow"]


def test_only_purchase_order_rules_are_mapped() -> None:
    m = map_requirements(wf_reqs(rule(document=PurchasingDocument.MATERIAL_REQUEST)))
    assert [(u.requirement_id, u.kind) for u in m.unsupported if u.blocking] == [("rule-po", "not_mapped_yet")]


def test_protected_roles_listed_and_long_ids_fit() -> None:
    long_id = "role-" + "x" * 59
    r = Role(id=long_id, name="Auditor", protected=True)
    m = map_requirements(reqs(roles=(r,)))
    assert m.protected_roles == {"Auditor"}
    assert all(len(o.keel_id) <= 64 for o in m.objects)
    assert len({o.keel_id for o in m.objects}) == len(m.objects)


def test_draft_editor_prefers_a_role_that_only_requests() -> None:
    head_can_create = HEAD.model_copy(
        update={
            "may": {
                PurchasingDocument.PURCHASE_ORDER: frozenset({Action.READ, Action.CREATE, Action.WRITE, Action.SUBMIT})
            }
        }
    )
    wf = by_id(wf_reqs(roles=(REQUESTER, head_can_create, TREASURER)))["erp-workflow-rule-po"]
    assert wf.fields["states"][0]["allow_edit"] == "Town Clerk"  # not "Department Head", although it sorts first
    submitters = [t["allowed"] for t in wf.fields["transitions"] if t["action"] == "Submit for Approval"]
    assert submitters == ["Town Clerk", "Department Head"]


def test_currency_values_are_numbers_and_never_rounded() -> None:
    from decimal import Decimal

    from keel_erpnext.mapping import currency_value

    assert currency_value(Decimal("64000.00")) == 64000
    assert currency_value(Decimal("1234.56")) == 1234.56
    with pytest.raises(ValueError, match="exactly"):
        currency_value(Decimal("12345678901234567.89"))
