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

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from pydantic import JsonValue

from keel_spec.models import (
    ORGANIZATION_ID,
    Account,
    Budget,
    CheckedAt,
    Requirements,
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
    "fields": [
        {"fieldname": "fund_name", "label": "Fund Name", "fieldtype": "Data", "reqd": 1, "unique": 1},
    ],
}
"""The Fund doctype as built on live Harrison (config log, m2_finish.py). Creating it is DDL, which a database
rollback does not undo (stage-1 gotcha): step 2.5 applies it as a logged, non-transactional step."""

UnsupportedKind = Literal["erpnext_cannot", "not_mapped_yet"]


@dataclass(frozen=True)
class Unsupported:
    """A requirement Keel cannot realise as written. Becomes an open question; the plan is blocked until then."""

    requirement_id: str
    kind: UnsupportedKind
    reason: str
    evidence: str


@dataclass(frozen=True)
class Mapping:
    objects: tuple[Obj, ...]
    unsupported: tuple[Unsupported, ...]


def account_name(number: str, name: str, abbr: str) -> str:
    return f"{number} - {name} - {abbr}"


def cost_center_name(name: str, abbr: str) -> str:
    return f"{name} - {abbr}"


def fiscal_year_name(start_year: int, end_year: int) -> str:
    """ERPNext names a fiscal year by its `year` field. Keel uses "2026" for a calendar year and "2026-2027" for a
    year that spans two (the "2026-2027" form is a Keel convention, not observed on ERPNext)."""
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

    for r in sorted(req.roles, key=lambda r: r.id):
        unsupported.append(Unsupported(r.id, "not_mapped_yet", "roles are mapped in step 2.4b", "docs/tasks.md"))
    for rule in sorted(req.approval_rules, key=lambda r: r.id):
        unsupported.append(
            Unsupported(rule.id, "not_mapped_yet", "approval rules are mapped in step 2.4b", "docs/tasks.md")
        )
    return Mapping(objects=tuple(objects), unsupported=tuple(unsupported))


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
    fields: dict[str, JsonValue] = {"budget_amount": str(b.amount)}
    for stage, (applicable, annual, monthly) in _STAGE_FIELDS.items():
        on = stage in b.checked_at
        fields[applicable] = int(on)
        if on:  # actions of an unchecked stage have no effect and are left as they are
            fields[annual] = _ACTION[b.annual_overrun.value]
            fields[monthly] = _ACTION[b.monthly_overrun.value]
    return fields
