"""P02, P04, P05, P10, P15 / checklist rows 2, 4, 5, 10, 15 / scenario S1, on a fresh clone of live Harrison.

Needs the D-14 fix on live (2026-11-29, config log row 43): every budget has MR, PO and actual-expense checks on,
annual Stop, monthly Warn. Budgets used: Human Resource 5000 and Accounting 3600 on 5201 Administrative Expenses.
Order matters inside this module (tests consume the same budgets), so tests run top to bottom.
"""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

HR, ACCT, FUND = "Human Resource - TOH", "Accounting - TOH", "General Fund"
OBS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P10",
        10,
        "At which stages a budget Stop applies (MR, PO, actual expense); what is recorded on a Stop "
        "(row 2); budgets per fund (rows 4, 15); fund mandatory on GL (row 5).",
        ANSWER,
        OBS,
        admin,
    )


ANSWER = (
    "With applicable_on_* on, annual Stop blocks at all three stages: PO approval (417 BudgetError, PO stays "
    "Pending/docstatus 0, no Error Log row, nothing stored), MR submit (counts committed POs), and actual "
    "expense (Journal Entry submit). A Budget against the Fund dimension submits and is enforced on a Journal "
    "Entry line and on a PO whose item row carries the fund; the PO header fund is not copied to the item rows "
    "over REST, so a header-only fund PO is not checked. Fund mandatory for P&L (Accounting Dimension "
    "dimension_defaults.mandatory_for_pl) rejects a Journal Entry without a fund; a PO without a fund is still "
    "accepted (a PO makes no GL entry)."
)


def test_s1_over_budget_po_is_blocked_and_nothing_is_stored(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    name = po.pending_po(u["requester"], admin, item, sup, 6000, cc=HR)
    el0, cm0 = po.count(admin, "Error Log"), po.count(admin, "Comment", [["comment_type", "=", "Workflow"]])
    r = po.act(u["finance"], admin, name, "Approve")
    assert (r.status, r.exc) == (417, "BudgetError")
    assert po.state(admin, name) == ("Pending", 0, 6000.0)
    added = {
        "error_log": po.count(admin, "Error Log") - el0,
        "workflow_comments": po.count(admin, "Comment", [["comment_type", "=", "Workflow"]]) - cm0,
    }
    assert added == {"error_log": 0, "workflow_comments": 0}
    OBS["S1_PO_6000_vs_HR_5000"] = {
        "http": r.status,
        "exc": r.exc,
        "message": r.messages[:1],
        "state_after": po.state(admin, name),
        "rows_added": added,
    }


def test_under_budget_po_then_mr_blocked_collectively(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    name = po.pending_po(u["requester"], admin, item, sup, 4000, cc=HR)
    assert po.act(u["head"], admin, name, "Approve").ok
    r = po.result(
        u["requester"].post(
            "/api/resource/Material Request",
            json={
                "material_request_type": "Purchase",
                "company": po.COMPANY,
                "transaction_date": po.DATE,
                "schedule_date": po.DUE,
                "docstatus": 1,
                "items": [
                    {
                        "item_code": item,
                        "qty": 1,
                        "rate": 3000,
                        "schedule_date": po.DUE,
                        "cost_center": HR,
                        "expense_account": po.EXPENSE,
                        "uom": "Nos",
                        "conversion_factor": 1,
                    }
                ],
            },
        )
    )
    assert r.exc == "BudgetError" and "collectively" in " ".join(r.messages)
    OBS["PO_4000_HR_approved_then_MR_3000"] = {"http": r.status, "exc": r.exc, "message": r.messages[:1]}


def test_actual_expense_stop(admin) -> None:
    over = po.journal_entry(admin, 4000, ACCT)
    under = po.journal_entry(admin, 3000, ACCT)
    more = po.journal_entry(admin, 1000, ACCT)
    assert over.exc == "BudgetError" and under.ok and more.exc == "BudgetError"
    OBS["JE_on_Accounting_3600"] = {
        "4000": [over.status, over.exc],
        "3000": under.status,
        "then 1000": [more.status, more.exc],
    }


@pytest.fixture(scope="module")
def fund_budget(admin: httpx.Client) -> dict[str, Any]:
    body = {
        "budget_against": "Fund",
        "company": po.COMPANY,
        "fund": FUND,
        "account": po.EXPENSE,
        "from_fiscal_year": "2026",
        "to_fiscal_year": "2026",
        "budget_amount": 1000,
        "applicable_on_material_request": 1,
        "applicable_on_purchase_order": 1,
        "applicable_on_booking_actual_expenses": 1,
    }
    r = po.result(admin.post("/api/resource/Budget", json=body))
    assert r.ok and r.data
    s = po.result(
        admin.post(
            "/api/method/frappe.client.submit", json={"doc": json.dumps(po.get(admin, "Budget", r.data["name"]))}
        )
    )
    assert s.ok, (s.exc, s.messages)
    b = po.get(admin, "Budget", r.data["name"])
    OBS["fund_budget"] = {
        k: b[k] for k in ("name", "docstatus", "budget_against", "fund", "budget_amount", "budget_distribution_total")
    }
    return b


def test_fund_budget_enforced_on_po_item_fund_and_journal_entry(admin, cfg_users, fund_budget) -> None:
    u, item, sup = cfg_users
    assert fund_budget["docstatus"] == 1
    header = po.create_po(u["requester"], item, sup, 1500)
    po.result(u["requester"].put(f"/api/resource/Purchase Order/{header['name']}", json={"fund": FUND}))
    hdoc = po.get(admin, "Purchase Order", header["name"])
    assert hdoc["fund"] == FUND and [i.get("fund") for i in hdoc["items"]] == [None]
    with_item = po.pending_po(u["requester"], admin, item, sup, 1200, fund=FUND)
    assert [i.get("fund") for i in po.get(admin, "Purchase Order", with_item)["items"]] == [FUND]
    r = po.act(u["head"], admin, with_item, "Approve")
    assert r.exc == "BudgetError" and "Fund" in r.messages[0]
    je = po.journal_entry(admin, 1500, po.NO_BUDGET_CC, fund=FUND)
    assert je.exc == "BudgetError"
    je_nofund = po.journal_entry(admin, 1500, po.NO_BUDGET_CC)
    assert je_nofund.ok
    OBS["fund"] = {
        "PO_header_fund_copied_to_items": False,
        "PO_1200_item_fund_vs_1000": [r.status, r.exc, r.messages[:1]],
        "JE_1500_with_fund": [je.status, je.exc],
        "JE_1500_without_fund": je_nofund.status,
    }


def test_fund_mandatory_on_pl_entries(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    r = po.result(
        admin.put(
            "/api/resource/Accounting Dimension/Fund",
            json={"dimension_defaults": [{"company": po.COMPANY, "mandatory_for_pl": 1, "mandatory_for_bs": 0}]},
        )
    )
    assert r.ok
    try:
        no_fund = po.journal_entry(admin, 100, po.NO_BUDGET_CC)
        with_fund = po.journal_entry(admin, 100, po.NO_BUDGET_CC, fund=FUND)
        po_no_fund = po.create_po(u["requester"], item, sup, 100)["name"]
        submitted = po.act(u["requester"], admin, po_no_fund, "Submit for Approval")
    finally:
        po.result(admin.put("/api/resource/Accounting Dimension/Fund", json={"dimension_defaults": []}))
    assert no_fund.exc == "ValidationError" and "is required for 'Profit and Loss'" in no_fund.messages[0]
    assert with_fund.ok and submitted.ok
    OBS["fund_mandatory_for_pl"] = {
        "JE_without_fund": [no_fund.status, no_fund.messages[:1]],
        "JE_with_fund": with_fund.status,
        "PO_without_fund_submit_for_approval": submitted.status,
    }
