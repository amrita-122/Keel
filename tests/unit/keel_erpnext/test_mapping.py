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
    ApprovalRule,
    ApprovalTier,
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
    assert f["budget_amount"] == "64000.00"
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


def test_roles_and_approval_rules_are_reported_until_2_4b() -> None:
    r = reqs(
        roles=(Role(id="role-head", name="Head"),),
        approval_rules=(
            ApprovalRule(
                id="rule-po",
                document=PurchasingDocument.PURCHASE_ORDER,
                amount_includes_tax=True,
                tiers=(ApprovalTier(up_to=None, approver_roles=frozenset({"role-head"})),),
                self_approval_allowed=False,
                higher_tier_may_approve=True,
            ),
        ),
    )
    kinds = {(u.requirement_id, u.kind) for u in map_requirements(r).unsupported}
    assert kinds == {("role-head", "not_mapped_yet"), ("rule-po", "not_mapped_yet")}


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
