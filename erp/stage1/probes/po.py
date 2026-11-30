"""Purchase Order, workflow and budget helpers for stage-1 probes. Scratch clones only (clients come from probes.scratch)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from probes.scratch import ProbeError, exc_type

COMPANY = "Town of Harrison"
EXPENSE = "5201 - Administrative Expenses - TOH"
CASH = "1110 - Cash - TOH"
NO_BUDGET_CC = "Main - TOH"  # no Budget row on this cost centre in live Harrison
DATE, DUE = "2026-12-01", "2026-12-05"  # explicit, inside FY 2026 (CLAUDE.md: never "today")
WORKFLOW = "PO order"


@dataclass(frozen=True)
class Result:
    status: int
    exc: str | None
    messages: list[str]
    data: dict[str, Any] | None

    @property
    def ok(self) -> bool:
        return self.status == 200


def _strip(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s)[:300]


def result(r: httpx.Response) -> Result:
    try:
        j = r.json()
    except ValueError:
        return Result(r.status_code, None, [r.text[:300]], None)
    msgs = [_strip(json.loads(x).get("message", "")) for x in json.loads(j.get("_server_messages") or "[]")]
    data = j.get("data") or (j.get("message") if isinstance(j.get("message"), dict) else None)
    return Result(r.status_code, j.get("exc_type"), msgs, data)


def get(admin: httpx.Client, doctype: str, name: str) -> dict[str, Any]:
    r = admin.get(f"/api/resource/{doctype}/{name}")
    if r.status_code != 200:
        raise ProbeError(f"read {doctype} {name}: HTTP {r.status_code}")
    return r.json()["data"]


def state(admin: httpx.Client, name: str) -> tuple[str, int, float]:
    d = get(admin, "Purchase Order", name)
    return d["workflow_state"], d["docstatus"], d["grand_total"]


def create_po(
    c: httpx.Client, item: str, supplier: str, amount: float, cc: str = NO_BUDGET_CC, fund: str | None = None
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "item_code": item,
        "qty": 1,
        "rate": amount,
        "schedule_date": DUE,
        "cost_center": cc,
        "expense_account": EXPENSE,
    }
    body: dict[str, Any] = {
        "supplier": supplier,
        "company": COMPANY,
        "transaction_date": DATE,
        "schedule_date": DUE,
        "items": [row],
    }
    if fund:
        body["fund"] = row["fund"] = fund
    r = c.post("/api/resource/Purchase Order", json=body)
    if r.status_code != 200:
        raise ProbeError(f"create PO {amount}: HTTP {r.status_code} {exc_type(r)}")
    return r.json()["data"]


def act(c: httpx.Client, admin: httpx.Client, name: str, action: str) -> Result:
    """apply_workflow as the user behind `c`, on the current saved version of the PO."""
    doc = get(admin, "Purchase Order", name)
    return result(
        c.post("/api/method/frappe.model.workflow.apply_workflow", json={"doc": json.dumps(doc), "action": action})
    )


def submit_direct(c: httpx.Client, admin: httpx.Client, name: str) -> Result:
    """frappe.client.submit: the plain document submit, not a workflow action."""
    doc = get(admin, "Purchase Order", name)
    return result(c.post("/api/method/frappe.client.submit", json={"doc": json.dumps(doc)}))


def pending_po(
    c: httpx.Client,
    admin: httpx.Client,
    item: str,
    supplier: str,
    amount: float,
    cc: str = NO_BUDGET_CC,
    fund: str | None = None,
) -> str:
    name = create_po(c, item, supplier, amount, cc, fund)["name"]
    r = act(c, admin, name, "Submit for Approval")
    if not r.ok:
        raise ProbeError(f"Submit for Approval {name}: {r.status} {r.exc} {r.messages}")
    return name


def count(admin: httpx.Client, doctype: str, filters: list[list[Any]] | None = None) -> int:
    r = admin.get(
        "/api/method/frappe.client.get_count", params={"doctype": doctype, "filters": json.dumps(filters or [])}
    )
    r.raise_for_status()
    return int(r.json()["message"])


def workflow_comments(admin: httpx.Client, name: str) -> list[str]:
    r = admin.get(
        "/api/resource/Comment",
        params={
            "filters": json.dumps(
                [
                    ["reference_doctype", "=", "Purchase Order"],
                    ["reference_name", "=", name],
                    ["comment_type", "=", "Workflow"],
                ]
            ),
            "fields": json.dumps(["content"]),
        },
    )
    r.raise_for_status()
    return [c["content"] for c in r.json()["data"]]


def set_self_approval(admin: httpx.Client, flags: dict[str, int]) -> list[tuple[str, str, int]]:
    """Set allow_self_approval per transition action (clone only). Returns (state, action, flag) as saved."""
    wf = get(admin, "Workflow", WORKFLOW)
    for t in wf["transitions"]:
        t["allow_self_approval"] = flags.get(t["action"], t["allow_self_approval"])
    r = admin.put(f"/api/resource/Workflow/{WORKFLOW}", json={"transitions": wf["transitions"]})
    if r.status_code != 200:
        raise ProbeError(f"save workflow: HTTP {r.status_code} {exc_type(r)}")
    return [(t["state"], t["action"], t["allow_self_approval"]) for t in r.json()["data"]["transitions"]]


def journal_entry(admin: httpx.Client, amount: float, cc: str, fund: str | None = None) -> Result:
    rows: list[dict[str, Any]] = [
        {"account": EXPENSE, "debit_in_account_currency": amount, "cost_center": cc},
        {"account": CASH, "credit_in_account_currency": amount, "cost_center": cc},
    ]
    if fund:
        for row in rows:
            row["fund"] = fund
    return result(
        admin.post(
            "/api/resource/Journal Entry",
            json={
                "company": COMPANY,
                "posting_date": DATE,
                "voucher_type": "Journal Entry",
                "accounts": rows,
                "docstatus": 1,
            },
        )
    )


_ROW_META = {
    "name",
    "owner",
    "creation",
    "modified",
    "modified_by",
    "parent",
    "parentfield",
    "parenttype",
    "idx",
    "doctype",
    "docstatus",
}


def workflow_snapshot(admin: httpx.Client) -> dict[str, list[dict[str, Any]]]:
    """States and transitions without row ids. Re-sending old row ids for deleted rows returned 200 but did not
    re-create them (seen 2026-11-29), so a restore must send fresh rows."""
    wf = get(admin, "Workflow", WORKFLOW)
    return {
        k: [{f: v for f, v in row.items() if f not in _ROW_META} for row in wf[k]] for k in ("states", "transitions")
    }


def workflow_restore(admin: httpx.Client, snap: dict[str, list[dict[str, Any]]]) -> None:
    r = admin.put(f"/api/resource/Workflow/{WORKFLOW}", json=snap)
    if r.status_code != 200 or workflow_snapshot(admin) != snap:
        raise ProbeError("workflow restore did not reproduce the snapshot")


def trace(admin: httpx.Client, name: str) -> dict[str, Any]:
    """Everything ERPNext stores about one PO that could tell its evidence state."""

    def rows(doctype: str, filters: list[list[Any]], fields: list[str]) -> list[dict[str, Any]]:
        r = admin.get(
            f"/api/resource/{doctype}",
            params={
                "filters": json.dumps(filters),
                "fields": json.dumps(fields),
                "limit_page_length": 100,
                "order_by": "creation asc",
            },
        )
        r.raise_for_status()
        return r.json()["data"]

    return {
        "po": list(state(admin, name)),
        "versions": [
            [v["owner"], json.loads(v["data"]).get("changed")]
            for v in rows(
                "Version", [["ref_doctype", "=", "Purchase Order"], ["docname", "=", name]], ["owner", "data"]
            )
        ],
        "workflow_comments": [
            [c["content"], c["owner"]]
            for c in rows(
                "Comment",
                [
                    ["reference_doctype", "=", "Purchase Order"],
                    ["reference_name", "=", name],
                    ["comment_type", "=", "Workflow"],
                ],
                ["content", "owner"],
            )
        ],
        "workflow_actions": sorted(
            [w["workflow_state"], w["status"]]
            for w in rows(
                "Workflow Action",
                [["reference_doctype", "=", "Purchase Order"], ["reference_name", "=", name]],
                ["workflow_state", "status"],
            )
        ),
        "error_log_rows": len(rows("Error Log", [["reference_name", "=", name]], ["name"])),
    }


def budget_for(admin: httpx.Client, cost_center: str) -> str:
    """Name of the submitted budget on a cost centre (names change on each revise, so never hard-coded)."""
    r = admin.get(
        "/api/resource/Budget",
        params={"filters": json.dumps([["cost_center", "=", cost_center], ["docstatus", "=", 1]])},
    )
    r.raise_for_status()
    names = [d["name"] for d in r.json()["data"]]
    if len(names) != 1:
        raise ProbeError(f"expected one submitted budget on {cost_center}, got {names}")
    return names[0]


def versions_of(admin: httpx.Client, doctype: str, name: str) -> list[Any]:
    r = admin.get(
        "/api/resource/Version",
        params={
            "filters": json.dumps([["ref_doctype", "=", doctype], ["docname", "=", name]]),
            "fields": json.dumps(["data"]),
            "order_by": "creation asc",
            "limit_page_length": 500,
        },
    )
    r.raise_for_status()
    return [json.loads(v["data"]).get("changed") for v in r.json()["data"]]


def rename(c: httpx.Client, doctype: str, old: str, new: str) -> Result:
    return result(
        c.post(
            "/api/method/frappe.model.rename_doc.update_document_title",
            json={"doctype": doctype, "docname": old, "name": new},
        )
    )


def rename_cost_center(c: httpx.Client, old: str, new_title: str) -> Result:
    return result(
        c.post(
            "/api/method/erpnext.accounts.utils.update_cost_center",
            json={
                "docname": old,
                "cost_center_name": new_title,
                "cost_center_number": "",
                "company": COMPANY,
                "merge": False,
            },
        )
    )
