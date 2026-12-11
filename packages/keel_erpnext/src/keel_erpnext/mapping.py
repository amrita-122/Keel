"""Requirements → ERPNext objects, in dependency order (brief §6 implementation layer; Phase 2 step 2.4a).

Deterministic: the same requirements always give the same objects. Every doctype, field and naming rule here was
read or observed on the scratch bench (Frappe 16.55.1, ERPNext 16.53.0) on 2026-12-06:
- field names and Select options: DocType metadata of the scratch site (step 2.4a field check);
- names: Account "<number> - <name> - <abbr>", Cost Center "<name> - <abbr>" (or "<number> - <name> - <abbr>" when it
  has a number), root cost centre "<company> - <abbr>", Fiscal Year named by `year`; the five root accounts of the
  "Standard with Numbers" chart (observed on a clone of live Harrison);
- a Budget with a cost centre and a fund is checked as two separate limits, never "both together" (probe P23).

What is not mapped is never dropped silently: it comes back as an `Unsupported` entry, and a plan that has any is
blocked until a human answers it (approved 2026-12-06). Roles and approval rules are mapped in step 2.4b; until then
they are reported as `not_mapped_yet`.

Choices (stated in docs/tasks.md, 2.4a): department and fund codes are Keel-side identifiers and are not written to
ERPNext (a cost-centre number changes the record's name, so live Harrison's cost centres would no longer match; the
Fund doctype has only `fund_name`). The company is set up with the "Standard with Numbers" chart (stage-1 row 8).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from pydantic import JsonValue

from keel_spec.models import (
    ORGANIZATION_ID,
    Account,
    Action,
    ApprovalRule,
    ApproverScope,
    Budget,
    CheckedAt,
    PurchasingDocument,
    Requirements,
    Role,
    RootType,
)
from keel_spec.models import ImplementationObject as Obj

CHART = "Standard with Numbers"
CHART_ROOTS: dict[RootType, tuple[str, str]] = {
    RootType.ASSET: ("1000", "Application of Funds (Assets)"),
    RootType.LIABILITY: ("2000", "Source of Funds (Liabilities)"),
    RootType.EQUITY: ("3000", "Equity"),
    RootType.INCOME: ("4000", "Income"),
    RootType.EXPENSE: ("5000", "Expenses"),
}
"""Root accounts of the Standard with Numbers chart, observed 2026-12-06. A spec account without a parent goes
under the root of its root type."""

_ROOT_TYPE = {r: r.value.capitalize() for r in RootType}  # Select options: Asset, Liability, Equity, Income, Expense
_ACTION = {"stop": "Stop", "warn": "Warn", "ignore": "Ignore"}

# Budget fields per checked stage: (applicable checkbox, annual action, accumulated monthly action).
_STAGE_FIELDS: dict[CheckedAt, tuple[str, str, str]] = {
    CheckedAt.MATERIAL_REQUEST: (
        "applicable_on_material_request",
        "action_if_annual_budget_exceeded_on_mr",
        "action_if_accumulated_monthly_budget_exceeded_on_mr",
    ),
    CheckedAt.PURCHASE_ORDER: (
        "applicable_on_purchase_order",
        "action_if_annual_budget_exceeded_on_po",
        "action_if_accumulated_monthly_budget_exceeded_on_po",
    ),
    CheckedAt.ACTUAL_EXPENSE: (
        "applicable_on_booking_actual_expenses",
        "action_if_annual_budget_exceeded",
        "action_if_accumulated_monthly_budget_exceeded",
    ),
}

FUND_DOCTYPE_FIELDS: dict[str, JsonValue] = {
    "module": "Accounts",
    "custom": 1,
    "autoname": "field:fund_name",
    "naming_rule": "By fieldname",
    "title_field": "fund_name",
    "track_changes": 1,
    "fields": [
        {"fieldname": "fund_name", "label": "Fund Name", "fieldtype": "Data", "reqd": 1, "unique": 1},
    ],
}
"""The Fund doctype as built on live Harrison (config log, m2_finish.py). Creating it is DDL, which a database
rollback does not undo (stage-1 gotcha): step 2.5 applies it as a logged, non-transactional step."""

DOCTYPES: dict[PurchasingDocument, str] = {
    PurchasingDocument.MATERIAL_REQUEST: "Material Request",
    PurchasingDocument.PURCHASE_ORDER: "Purchase Order",
    PurchasingDocument.PURCHASE_RECEIPT: "Purchase Receipt",
    PurchasingDocument.PURCHASE_INVOICE: "Purchase Invoice",
    PurchasingDocument.BUDGET: "Budget",
}
_DOC_ABBR = {
    PurchasingDocument.MATERIAL_REQUEST: "mr",
    PurchasingDocument.PURCHASE_ORDER: "po",
    PurchasingDocument.PURCHASE_RECEIPT: "pr",
    PurchasingDocument.PURCHASE_INVOICE: "pi",
    PurchasingDocument.BUDGET: "budget",
}
PERM_FLAGS = ("read", "write", "create", "submit", "cancel")
"""The managed permission flags (brief §6); Custom DocPerm field names equal the spec's action names."""

TRACKED_BY_PROPERTY_SETTER = ("Fiscal Year", "Cost Center")
"""Managed doctypes whose `track_changes` is 0 by default in ERPNext 16.53.0 (read 2026-12-07). Account, Company,
Role, Workflow and Budget already have it on. Fund gets it in its own DocType definition."""

# Workflow (stage-1 rows 6, 9, 13; live Harrison's "PO order" uses the same states and actions).
DRAFT, PENDING, APPROVED, REJECTED = "Draft", "Pending", "Approved", "Rejected"
SUBMIT, APPROVE, REJECT = "Submit for Approval", "Approve", "Reject"
WORKFLOW_NAME = "Purchase Order Approval"

UnsupportedKind = Literal["erpnext_cannot", "not_mapped_yet", "spec_gap", "plan_rule", "reported"]


@dataclass(frozen=True)
class Unsupported:
    """A requirement Keel cannot realise as written. Becomes an open question; the plan is blocked until then.
    Kind `reported` is the exception: a known limit that is shown with the plan but does not block it."""

    requirement_id: str
    kind: UnsupportedKind
    reason: str
    evidence: str

    @property
    def blocking(self) -> bool:
        return self.kind != "reported"


@dataclass(frozen=True)
class Mapping:
    objects: tuple[Obj, ...]
    unsupported: tuple[Unsupported, ...]
    protected_roles: frozenset[str] = frozenset()
    """ERPNext names of protected roles, for plan rule R4."""
    setup: dict[str, JsonValue] | None = None
    """The setup wizard's answers, used only when the site is empty (`setup_complete = 0`). None if the spec lacks
    something the wizard needs; `setup_gap` then says what."""
    setup_gap: str = ""


SETUP_LANGUAGE = "English"
"""Claude's choice: the spec has no language; every Keel client so far is English-speaking."""


def setup_args(req: Requirements) -> tuple[dict[str, JsonValue] | None, str]:
    """Answers for `frappe.desk.page.setup_wizard.setup_wizard.setup_complete` (stage-1 row 8, P08), or a reason.

    Read in the scratch bench's source (Frappe 16.55.1, ERPNext 16.53.0) on 2026-12-07:
    - no `email` → `create_or_update_user` returns at once: no User is created (`setup_wizard.py:316-319`);
    - `timezone` is written to System Settings, whose `time_zone` is mandatory, so the wizard needs it;
    - the wizard creates the Company with the chosen chart, its root and "Main" cost centres, and one Fiscal Year
      named "<start year>" or "<start year>-<start year + 1>" (`install_fixtures.get_fy_details`).
    The fiscal year given to the wizard is the spec's earliest; the others are created by the normal plan."""
    org = req.organization
    if org.timezone is None:
        return None, "organization.timezone is needed to set up an empty site (the setup wizard requires it)"
    fy = min(req.fiscal_years, key=lambda f: (f.start, f.id))
    return {
        "language": SETUP_LANGUAGE,
        "country": org.country,
        "timezone": org.timezone,
        "currency": org.currency,
        "company_name": org.name,
        "company_abbr": org.abbreviation,
        "chart_of_accounts": CHART,
        "fy_start_date": fy.start.isoformat(),
        "fy_end_date": fy.end.isoformat(),
        "enable_telemetry": 0,
        "setup_demo": 0,
    }, ""


def account_name(number: str, name: str, abbr: str) -> str:
    return f"{number} - {name} - {abbr}"


def cost_center_name(name: str, abbr: str) -> str:
    return f"{name} - {abbr}"


def fiscal_year_name(start_year: int, end_year: int) -> str:
    """ERPNext names a fiscal year by its `year` field. Keel uses "2026" for a calendar year and "2026-2027" for a
    year that spans two; the setup wizard names its fiscal year the same way (`install_fixtures.get_fy_details`, read
    2026-12-07), but other naming of a spanning year is not observed on ERPNext."""
    return str(start_year) if start_year == end_year else f"{start_year}-{end_year}"


def map_requirements(req: Requirements) -> Mapping:
    org = req.organization
    company, abbr = org.name, org.abbreviation
    objects: list[Obj] = []
    unsupported: list[Unsupported] = []

    objects.append(
        Obj(
            keel_id="erp-company",
            doctype="Company",
            natural_key={"company_name": company},
            fields={
                "abbr": abbr,
                "default_currency": org.currency,
                "country": org.country,
                "chart_of_accounts": CHART,
            },
            realises=frozenset({ORGANIZATION_ID}),
        )
    )

    fy_names: dict[str, str] = {}
    for fy in sorted(req.fiscal_years, key=lambda f: (f.start, f.id)):
        fy_names[fy.id] = fiscal_year_name(fy.start.year, fy.end.year)
        objects.append(
            Obj(
                keel_id=fy.id,
                doctype="Fiscal Year",
                natural_key={"year": fy_names[fy.id]},
                fields={"year_start_date": fy.start.isoformat(), "year_end_date": fy.end.isoformat()},
                realises=frozenset({fy.id}),
            )
        )

    accounts = {a.id: a for a in req.accounts}
    root_numbers = {number: rt for rt, (number, _) in CHART_ROOTS.items()}
    refused: set[str] = set()
    for a in _parents_first(req.accounts):
        if a.parent in refused:
            refused.add(a.id)
            unsupported.append(
                Unsupported(a.id, "erpnext_cannot", f"its parent account {a.parent!r} cannot be realised", "above")
            )
            continue
        if a.number in root_numbers:
            refused.add(a.id)
            unsupported.append(
                Unsupported(
                    a.id,
                    "erpnext_cannot",
                    f"account number {a.number} is the {CHART!r} chart's root account for "
                    f"{root_numbers[a.number].value}; choose another number or make it a child account",
                    "chart roots observed 2026-12-06 (step 2.4a naming check)",
                )
            )
            continue
        if a.parent is not None:
            p = accounts[a.parent]
            parent = account_name(p.number, p.name, abbr)
        else:
            root_number, root_name = CHART_ROOTS[a.root_type]
            parent = account_name(root_number, root_name, abbr)
        objects.append(
            Obj(
                keel_id=a.id,
                doctype="Account",
                natural_key={"company": company, "account_number": a.number},
                fields={
                    "account_name": a.name,
                    "root_type": _ROOT_TYPE[a.root_type],
                    "is_group": int(a.is_group),
                    "parent_account": parent,
                },
                realises=frozenset({a.id}),
            )
        )

    root_cc = cost_center_name(company, abbr)
    for d in sorted(req.departments, key=lambda d: d.id):
        objects.append(
            Obj(
                keel_id=d.id,
                doctype="Cost Center",
                natural_key={"company": company, "cost_center_name": d.name},
                fields={"is_group": 0, "parent_cost_center": root_cc},
                realises=frozenset({d.id}),
            )
        )

    if req.funds:
        fund_ids = frozenset(f.id for f in req.funds)
        objects.append(
            Obj(
                keel_id="erp-fund-doctype",
                doctype="DocType",
                natural_key={"name": "Fund"},
                fields=FUND_DOCTYPE_FIELDS,
                realises=fund_ids,
            )
        )
        objects.append(
            Obj(
                keel_id="erp-fund-dimension",
                doctype="Accounting Dimension",
                natural_key={"document_type": "Fund"},
                fields={"label": "Fund", "disabled": 0},
                realises=fund_ids,
            )
        )
        for f in sorted(req.funds, key=lambda f: f.id):
            objects.append(
                Obj(
                    keel_id=f.id,
                    doctype="Fund",
                    natural_key={"fund_name": f.name},
                    fields={},
                    realises=frozenset({f.id}),
                )
            )

    departments = {d.id: d for d in req.departments}
    for b in sorted(req.budgets, key=lambda b: b.id):
        problem = _budget_problem(b)
        if problem is None and b.account in refused:
            problem = Unsupported(b.id, "erpnext_cannot", f"its account {b.account!r} cannot be realised", "above")
        if problem is not None:
            unsupported.append(problem)
            continue
        acct = accounts[b.account]
        objects.append(
            Obj(
                keel_id=b.id,
                doctype="Budget",
                natural_key={
                    "company": company,
                    "budget_against": "Cost Center",
                    "cost_center": cost_center_name(departments[b.department].name, abbr),
                    "account": account_name(acct.number, acct.name, abbr),
                    "from_fiscal_year": fy_names[b.fiscal_year],
                    "to_fiscal_year": fy_names[b.fiscal_year],
                    "docstatus": 1,
                },
                fields=_budget_fields(b),
                realises=frozenset({b.id}),
            )
        )

    roles = sorted(req.roles, key=lambda r: r.id)
    # Roles come before budgets in the order (brief §6); nothing in a budget refers to a role, so they are inserted
    # here, ahead of the first budget.
    first_budget = next((i for i, o in enumerate(objects) if o.doctype == "Budget"), len(objects))
    objects[first_budget:first_budget] = [_role(r) for r in roles]

    for rule in sorted(req.approval_rules, key=lambda r: r.id):
        if rule.document is not PurchasingDocument.PURCHASE_ORDER:
            unsupported.append(
                Unsupported(
                    rule.id,
                    "not_mapped_yet",
                    f"only purchase-order approval rules are mapped in Phase 2 ({rule.document.value} is not)",
                    "docs/tasks.md 2.4b",
                )
            )
            continue
        objs, notes = _workflow(rule, {r.id: r for r in roles})
        objects += objs
        unsupported += notes

    for r in roles:
        objects += _permissions(r)
    if req.approval_rules or req.roles:
        unsupported.append(
            Unsupported(
                ORGANIZATION_ID,
                "reported",
                "Keel manages permissions on the five purchasing doctypes only. Users also need read access to "
                "supporting records (Item, Supplier, Company...), normally through a standard role such as Purchase "
                "User; their administrator assigns it, Keel does not",
                "stage1-findings gotcha 'Approver roles need document access too'; brief §6 managed scope",
            )
        )

    tracked = {"Fiscal Year": [f.id for f in req.fiscal_years], "Cost Center": [d.id for d in req.departments]}
    for doctype in TRACKED_BY_PROPERTY_SETTER:
        if tracked[doctype]:
            objects.append(
                Obj(
                    keel_id="erp-track-" + doctype.lower().replace(" ", "-"),
                    doctype="Property Setter",
                    natural_key={"doc_type": doctype, "property": "track_changes", "doctype_or_field": "DocType"},
                    fields={"value": "1", "property_type": "Check"},
                    realises=frozenset(tracked[doctype]),
                )
            )
    protected = frozenset(r.name for r in roles if r.protected)
    setup, gap = setup_args(req)
    return Mapping(
        objects=tuple(objects),
        unsupported=tuple(unsupported),
        protected_roles=protected,
        setup=setup,
        setup_gap=gap,
    )


def _short_id(prefix: str, rest: str) -> str:
    """A Keel id within the 64-character limit; long ones end in a stable hash."""
    out = f"{prefix}-{rest}"
    if len(out) <= 64:
        return out
    return out[:55] + "-" + hashlib.sha256(out.encode()).hexdigest()[:8]


def _role(r: Role) -> Obj:
    return Obj(
        keel_id=_short_id("erp-role", r.id),
        doctype="Role",
        natural_key={"role_name": r.name},
        fields={"desk_access": 1, "disabled": 0},
        realises=frozenset({r.id}),
    )


def _permissions(r: Role) -> list[Obj]:
    """One doctype-level (permlevel 0, not if-owner) row per managed doctype. A role the spec gives no access to a
    doctype is checked only if a row exists (`if_absent: ignore`): there is nothing to create to say "no access"."""
    out: list[Obj] = []
    for doc in sorted(PurchasingDocument, key=lambda d: d.value):
        allowed = r.may.get(doc, frozenset[Action]())
        out.append(
            Obj(
                keel_id=_short_id(f"erp-perm-{_DOC_ABBR[doc]}", r.id),
                doctype="Custom DocPerm",
                natural_key={"parent": DOCTYPES[doc], "role": r.name, "permlevel": 0, "if_owner": 0},
                fields={flag: int(Action(flag) in allowed) for flag in PERM_FLAGS},
                if_absent="create" if allowed else "ignore",
                realises=frozenset({r.id}),
            )
        )
    return out


def _amount(value: object) -> str:
    """An amount inside a workflow condition (Python source text)."""
    return str(value)


def currency_value(value: Decimal) -> int | float:
    """A Currency field value as a JSON number. ERPNext compares it with numbers in `validate` without casting
    (`Budget.validate_budget_amount`: `self.budget_amount <= 0`), so a string raises TypeError → HTTP 500 (found on
    the scratch clone 2026-12-07). A value a float cannot hold exactly is refused rather than rounded."""
    if value == value.to_integral_value():
        return int(value)
    number = float(value)
    if Decimal(repr(number)) != value.normalize():
        raise ValueError(f"amount {value} cannot be sent to ERPNext exactly")
    return number


def _transition(
    state: str, action: str, next_state: str, allowed: str, self_ok: int, condition: str | None
) -> dict[str, JsonValue]:
    return {
        "state": state,
        "action": action,
        "next_state": next_state,
        "allowed": allowed,
        "allow_self_approval": self_ok,
        "condition": condition,
    }


def _workflow(rule: ApprovalRule, roles: dict[str, Role]) -> tuple[list[Obj], list[Unsupported]]:
    """Purchase-order approval rule → Workflow State and Action records and one Workflow.

    - Amount: `grand_total` (with tax) or `net_total` (without), both Currency fields of Purchase Order. Both route
      correctly: `grand_total` in stage-1 row 9 (P09), `net_total` in tests/integration/test_empty_site_build.py.
    - Tier i covers amounts up to and including its `up_to`. With `higher_tier_may_approve` a role may approve any
      amount up to its tier's limit; without it, only amounts above the previous tier's limit.
    - One transition per approver role (no native multi-approver transitions, row 9). Reject uses the same condition
      as Approve, so only a role that may approve an amount may reject it (Claude's choice; live allows any approver).
    - Self-approval: the spec flag on Approve and Reject; always allowed on Submit (row 6 and gotcha).
    - Requesters: every role that may create purchase orders, roles that are not approvers first. Draft is editable
      by the first requester, Pending and Rejected by the first lowest-tier approver, Approved by the first top-tier
      approver (Claude's choice;
      `allow_edit` takes one role, and the Approved editor can raise totals through Update Items, row 6).
    """
    notes: list[Unsupported] = []
    name = {rid: roles[rid].name for rid in roles}
    po = PurchasingDocument.PURCHASE_ORDER
    approvers = {rid for tier in rule.tiers for rid in tier.approver_roles}
    can_create = [r for r in roles.values() if Action.CREATE in r.may.get(po, frozenset[Action]())]
    # Roles that only request come first, so Draft is editable by a requester, not by an approver who can also create.
    requesters = [r.name for r in sorted(can_create, key=lambda r: (r.id in approvers, r.name))]
    if not requesters:
        notes.append(
            Unsupported(
                rule.id,
                "spec_gap",
                "no role in the spec may create purchase orders, so nobody could submit one for approval",
                "spec roles",
            )
        )
        return [], notes
    field = "grand_total" if rule.amount_includes_tax else "net_total"
    self_ok = int(rule.self_approval_allowed)
    transitions: list[JsonValue] = [_transition(DRAFT, SUBMIT, PENDING, r, 1, None) for r in requesters]
    decisions: list[tuple[str, str | None]] = []
    previous: str | None = None
    for tier in rule.tiers:
        upper = None if tier.up_to is None else f"doc.{field} <= {_amount(tier.up_to)}"
        lower = None if previous is None or rule.higher_tier_may_approve else f"doc.{field} > {previous}"
        condition = " and ".join(c for c in (lower, upper) if c) or None
        for rid in sorted(tier.approver_roles, key=lambda i: name[i]):
            decisions.append((name[rid], condition))
            if tier.approver_scope is ApproverScope.OWN_DEPARTMENT:
                notes.append(
                    Unsupported(
                        rule.id,
                        "reported",
                        f"{name[rid]} approves for its own department only: that needs per-person User Permissions, "
                        "which Keel never writes, so the workflow lets it approve for every department",
                        "ADR 0008",
                    )
                )
            missing = sorted({"read", "write", "submit"} - {a.value for a in roles[rid].may.get(po, frozenset())})
            if missing:
                notes.append(
                    Unsupported(
                        rule.id,
                        "reported",
                        f"approver role {name[rid]} lacks {', '.join(missing)} on Purchase Order; its users need "
                        "another role that has them, or approving fails with PermissionError",
                        "stage1-findings gotcha 'Approver roles need document access too'",
                    )
                )
        previous = None if tier.up_to is None else _amount(tier.up_to)
    for action, next_state in ((APPROVE, APPROVED), (REJECT, REJECTED)):
        transitions += [_transition(PENDING, action, next_state, r, self_ok, cond) for r, cond in decisions]
    first_tier = sorted(name[i] for i in rule.tiers[0].approver_roles)[0]
    top_tier = sorted(name[i] for i in rule.tiers[-1].approver_roles)[0]
    states: list[JsonValue] = [
        {"state": DRAFT, "doc_status": "0", "allow_edit": requesters[0]},
        {"state": PENDING, "doc_status": "0", "allow_edit": first_tier},
        {"state": APPROVED, "doc_status": "1", "allow_edit": top_tier},
        {"state": REJECTED, "doc_status": "0", "allow_edit": first_tier},
    ]
    realises = frozenset({rule.id, *rule.tiers[0].approver_roles})
    objs = [
        Obj(
            keel_id=_short_id("erp-wf-state", s.lower()),
            doctype="Workflow State",
            natural_key={"workflow_state_name": s},
            realises=frozenset({rule.id}),
        )
        for s in (DRAFT, PENDING, APPROVED, REJECTED)
    ]
    objs += [
        Obj(
            keel_id=_short_id("erp-wf-action", a.lower().replace(" ", "-")),
            doctype="Workflow Action Master",
            natural_key={"workflow_action_name": a},
            realises=frozenset({rule.id}),
        )
        for a in (SUBMIT, APPROVE, REJECT)
    ]
    objs.append(
        Obj(
            keel_id=_short_id("erp-workflow", rule.id),
            doctype="Workflow",
            natural_key={"document_type": DOCTYPES[po], "is_active": 1},
            fields={"states": states, "transitions": transitions},
            create_only={"workflow_name": WORKFLOW_NAME, "workflow_state_field": "workflow_state"},
            realises=realises,
        )
    )
    return objs, notes


def _parents_first(accounts: Iterable[Account]) -> list[Account]:
    """Parents before children; siblings by id. keel_spec already rejects unknown parents; a cycle is refused."""
    by_id = {a.id: a for a in accounts}
    out: list[Account] = []
    placed: set[str] = set()

    def visit(a: Account, path: tuple[str, ...]) -> None:
        if a.id in placed:
            return
        if a.id in path:
            raise ValueError("account parent cycle: " + " -> ".join((*path, a.id)))
        if a.parent is not None:
            visit(by_id[a.parent], (*path, a.id))
        placed.add(a.id)
        out.append(a)

    for a in sorted(by_id.values(), key=lambda a: a.id):
        visit(a, ())
    return out


def _budget_problem(b: Budget) -> Unsupported | None:
    if b.fund is not None:
        return Unsupported(
            b.id,
            "erpnext_cannot",
            "ERPNext cannot check one budget against a department and a fund together: a Budget with a cost "
            "centre and a fund is checked as two separate limits, so the fund would be capped at this amount "
            "across every department. Decide whether this budget is per department or per fund",
            "probe P23 (erp/stage1/evidence/P23.json)",
        )
    stages = b.checked_at
    if CheckedAt.MATERIAL_REQUEST in stages and not {CheckedAt.PURCHASE_ORDER, CheckedAt.ACTUAL_EXPENSE} <= stages:
        return Unsupported(
            b.id,
            "erpnext_cannot",
            "a material-request check needs the purchase-order and actual-expense checks too",
            "stage1-findings row 15 (budget.py:175)",
        )
    if CheckedAt.PURCHASE_ORDER in stages and CheckedAt.ACTUAL_EXPENSE not in stages:
        return Unsupported(
            b.id,
            "erpnext_cannot",
            "a purchase-order check needs the actual-expense check too",
            "stage1-findings row 15 (budget.py:175)",
        )
    return None


def _budget_fields(b: Budget) -> dict[str, JsonValue]:
    fields: dict[str, JsonValue] = {"budget_amount": currency_value(b.amount)}
    for stage, (applicable, annual, monthly) in _STAGE_FIELDS.items():
        on = stage in b.checked_at
        fields[applicable] = int(on)
        if on:  # actions of an unchecked stage have no effect and are left as they are
            fields[annual] = _ACTION[b.annual_overrun.value]
            fields[monthly] = _ACTION[b.monthly_overrun.value]
    return fields
