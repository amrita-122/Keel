"""P11 / checklist row 11: rename on Cost Center and other managed doctypes, and what it updates. Restores all names."""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

OBS: dict[str, Any] = {}
OLD, NEW = "Marketing - TOH", "Parks - TOH"


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P11",
        11,
        "Whether the Frappe rename API works for Cost Center and other managed doctypes, and what it updates.",
        "Cost Center: erpnext.accounts.utils.update_cost_center (needs Cost Center write: Accounts Manager yes, "
        "Purchase User 403) renames with force and updates links in Budget, PO items and posted GL Entries; it "
        "leaves an 'Edit' comment, no Version row (sets fields with db.set_value). Fund (custom, allow_rename 1) "
        "and Workflow renamed through update_document_title, and linked records follow; PO routing still works "
        "after a Workflow rename (looked up by document_type). Budget refuses rename.",
        OBS,
        admin,
    )


def test_cost_center_rename_updates_links(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    budget = po.budget_for(admin, OLD)
    p = po.pending_po(u["requester"], admin, item, sup, 500, cc=OLD)
    je = po.result(
        admin.post(
            "/api/resource/Journal Entry",
            json={
                "company": po.COMPANY,
                "posting_date": po.DATE,
                "voucher_type": "Journal Entry",
                "docstatus": 1,
                "accounts": [
                    {
                        "account": "5204 - Entertainment Expenses - TOH",
                        "debit_in_account_currency": 100,
                        "cost_center": OLD,
                    },
                    {"account": po.CASH, "credit_in_account_currency": 100, "cost_center": OLD},
                ],
            },
        )
    )
    assert je.ok and je.data
    denied = po.rename_cost_center(u["requester"], OLD, "Parks")
    assert (denied.status, denied.exc) == (403, "PermissionError")
    r = po.rename_cost_center(u["finance"], OLD, "Parks")
    try:
        assert r.ok and admin.get(f"/api/resource/Cost Center/{OLD}").status_code == 404
        gl = admin.get(
            "/api/resource/GL Entry",
            params={"filters": f'[["voucher_no","=","{je.data["name"]}"]]', "fields": '["cost_center"]'},
        ).json()["data"]
        linked = {
            "budget": po.get(admin, "Budget", budget)["cost_center"],
            "po_item": po.get(admin, "Purchase Order", p)["items"][0]["cost_center"],
            "gl_entries": sorted({g["cost_center"] for g in gl}),
        }
        trail = {
            "versions": po.versions_of(admin, "Cost Center", NEW),
            "comments": [
                c["content"]
                for c in admin.get(
                    "/api/resource/Comment",
                    params={
                        "filters": f'[["reference_doctype","=","Cost Center"],["reference_name","=","{NEW}"]]',
                        "fields": '["content"]',
                    },
                ).json()["data"]
            ],
        }
    finally:
        back = po.rename_cost_center(admin, NEW, "Marketing")
    assert back.ok and admin.get(f"/api/resource/Cost Center/{OLD}").status_code == 200
    assert linked == {"budget": NEW, "po_item": NEW, "gl_entries": [NEW]}
    assert trail["versions"] == [] and any("renamed from" in c for c in trail["comments"])
    OBS["cost_center"] = {
        "requester": [denied.status, denied.exc],
        "finance": r.status,
        "links_after": linked,
        "trail": trail,
        "renamed_back": back.status,
    }


def test_fund_workflow_budget_rename(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    p = po.create_po(u["requester"], item, sup, 100, fund="General Fund")["name"]
    assert po.get(admin, "DocType", "Fund")["allow_rename"] == 1
    f = po.rename(admin, "Fund", "General Fund", "Town General Fund")
    try:
        assert f.ok
        fund_on_po = po.get(admin, "Purchase Order", p)["items"][0]["fund"]
    finally:
        fb = po.rename(admin, "Fund", "Town General Fund", "General Fund")
    assert fb.ok and fund_on_po == "Town General Fund"
    w = po.rename(admin, "Workflow", po.WORKFLOW, "PO Approval")
    try:
        assert w.ok
        q = po.pending_po(u["requester"], admin, item, sup, 500)
        routed = po.act(u["head"], admin, q, "Approve")
    finally:
        wb = po.rename(admin, "Workflow", "PO Approval", po.WORKFLOW)
    assert wb.ok and routed.ok and po.state(admin, q)[:2] == ("Approved", 1)
    b = po.rename(admin, "Budget", po.budget_for(admin, "Sales - TOH"), "BUDGET-SALES")
    assert (b.status, b.messages) == (417, ["Budget not allowed to be renamed"])
    OBS["fund"] = {"allow_rename": 1, "rename": f.status, "po_item_fund_after": fund_on_po}
    OBS["workflow"] = {"rename": w.status, "po_routes_after_rename": routed.status}
    OBS["budget"] = [b.status, b.messages]
