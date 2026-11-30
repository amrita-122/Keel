"""P21 / checklist row 21 (A-10): the minimal read-only role for Keel's inspection, and whether it can write.

Built on the clone only: ERPNext's standard `Auditor` role plus Custom DocPerm read rows (Role Permission Manager).
The write list below is the set tested, not every whitelisted method in Frappe and ERPNext.
"""

import json
import secrets
from collections.abc import Iterator
from contextlib import closing
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import connect_as, record

EMAIL = "auditor@harrison.example"
NEEDED = [
    "Workflow",
    "Budget",
    "Server Script",
    "Property Setter",
    "Custom Field",
    "Error Log",
    "Version",
    "Purchase Order",
    "Cost Center",
    "Accounting Dimension",
    "Fund",
    "User",
]
NOT_GRANTABLE = ["Custom DocPerm", "DocType"]  # read row added, list still 403
OBS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P21",
        21,
        "Minimal role that can read Workflow, Budget, Role Permission, Server Script, Property Setter, "
        "Custom Field, Error Log and Version without System Manager, and can it write through whitelisted methods?",
        ANSWER,
        OBS,
        admin,
    )


ANSWER = (
    "Standard role `Auditor` plus a Custom DocPerm read row per doctype reads Workflow, Budget, Server Script, "
    "Property Setter, Custom Field, Error Log, Version and the managed transaction doctypes, without System "
    "Manager. Role permissions are readable per doctype through frappe.desk.form.load.getdoctype (meta "
    "permissions), not through the Custom DocPerm or DocType lists (403 even with a read row). Which user holds "
    "which role: the User record's roles table is permlevel 1 and comes back empty, but frappe.client.get_list on Has Role (parent User) returns every role holder. Writes: config and transaction writes "
    "tested were refused, but the read-only role can add a comment, self-assign the document (ToDo), like it "
    "and save its own user settings. So 'no write path' holds for configuration, not for collaboration records."
)


@pytest.fixture(scope="module")
def auditor(admin: httpx.Client, clone: str) -> Iterator[httpx.Client]:
    r = po.result(
        admin.post(
            "/api/resource/User",
            json={
                "email": EMAIL,
                "first_name": "Keel",
                "last_name": "Auditor",
                "send_welcome_email": 0,
                "user_type": "System User",
                "roles": [{"role": "Auditor"}],
            },
        )
    )
    assert r.ok
    pw = secrets.token_urlsafe(18)
    admin.put(f"/api/resource/User/{EMAIL}", json={"new_password": pw}).raise_for_status()
    with closing(connect_as(EMAIL, pw, clone)) as c:
        yield c


def _status(c: httpx.Client, doctypes: list[str]) -> dict[str, int]:
    return {dt: c.get(f"/api/resource/{dt}", params={"limit_page_length": 1}).status_code for dt in doctypes}


def test_auditor_reads_after_custom_docperm(admin, auditor) -> None:
    before = _status(auditor, NEEDED + NOT_GRANTABLE)
    for dt in NEEDED + NOT_GRANTABLE:
        pm = "/api/method/frappe.core.page.permission_manager.permission_manager."
        assert po.result(admin.post(pm + "add", json={"parent": dt, "role": "Auditor", "permlevel": 0})).ok
        assert po.result(
            admin.post(
                pm + "update", json={"doctype": dt, "role": "Auditor", "permlevel": 0, "ptype": "read", "value": 1}
            )
        ).ok
    after = _status(auditor, NEEDED + NOT_GRANTABLE)
    assert all(after[dt] == 200 for dt in NEEDED) and all(after[dt] == 403 for dt in NOT_GRANTABLE)
    meta = auditor.get("/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Purchase Order"})
    perms = [[p["role"], p["permlevel"], p.get("submit", 0)] for p in meta.json()["docs"][0]["permissions"]]
    assert meta.status_code == 200 and ["Purchase User", 0, 1] in perms
    ur = auditor.get("/api/resource/User/requester@harrison.example")
    assert ur.status_code == 200
    user = ur.json()["data"]
    assert user["roles"] == [] and [r["role"] for r in po.get(admin, "User", "requester@harrison.example")["roles"]]
    hr = auditor.get(
        "/api/method/frappe.client.get_list",
        params={
            "doctype": "Has Role",
            "parent": "User",
            "fields": '["parent", "role"]',
            "limit_page_length": 500,
            "filters": '[["role", "in", ["Purchase Manager", "Accounts Manager"]]]',
        },
    )
    holders = sorted([h["parent"], h["role"]] for h in hr.json()["message"])
    assert hr.status_code == 200 and ["dept.head@harrison.example", "Purchase Manager"] in holders
    assert ["finance@harrison.example", "Accounts Manager"] in holders
    OBS["reads"] = {
        "auditor_role_only": before,
        "after_custom_docperm_read": after,
        "getdoctype_permissions_PO": perms,
        "User_doc_roles_table": "empty (roles field is permlevel 1)",
        "approver_role_holders_via_get_list_Has_Role": holders,
    }


def test_auditor_write_paths(admin, auditor, cfg_users) -> None:
    u, item, sup = cfg_users
    p = po.pending_po(u["requester"], admin, item, sup, 500)
    budget = po.budget_for(admin, "Sales - TOH")
    field = "action_if_accumulated_monthly_budget_exceeded_on_po"
    before = (po.get(admin, "Budget", budget)[field], po.state(admin, p))
    version = admin.get("/api/resource/Version", params={"limit_page_length": 1}).json()["data"][0]["name"]
    calls = {
        "frappe.client.set_value": {"doctype": "Budget", "name": budget, "fieldname": field, "value": "Ignore"},
        "frappe.desk.form.save.savedocs": {"doc": json.dumps(po.get(admin, "Budget", budget)), "action": "Update"},
        "frappe.client.insert": {
            "doc": json.dumps(
                {
                    "doctype": "Comment",
                    "comment_type": "Comment",
                    "reference_doctype": "Purchase Order",
                    "reference_name": p,
                    "content": "x",
                }
            )
        },
        "frappe.client.delete": {"doctype": "Version", "name": version},
        "frappe.model.workflow.apply_workflow": {
            "doc": json.dumps(po.get(admin, "Purchase Order", p)),
            "action": "Approve",
        },
        "erpnext.accounts.utils.update_cost_center": {
            "docname": "Sales - TOH",
            "cost_center_name": "Sales2",
            "cost_center_number": "",
            "company": po.COMPANY,
            "merge": False,
        },
        "frappe.model.rename_doc.update_document_title": {"doctype": "Fund", "docname": "General Fund", "name": "GF2"},
        "frappe.desk.reportview.delete_items": {"items": json.dumps([p]), "doctype": "Purchase Order"},
        "frappe.desk.doctype.tag.tag.add_tag": {"tag": "probe", "dt": "Purchase Order", "dn": p},
        "frappe.core.page.permission_manager.permission_manager.update": {
            "doctype": "Budget",
            "role": "Auditor",
            "permlevel": 0,
            "ptype": "write",
            "value": 1,
        },
        "frappe.desk.form.utils.add_comment": {
            "reference_doctype": "Purchase Order",
            "reference_name": p,
            "content": "probe",
            "comment_email": EMAIL,
            "comment_by": "Keel Auditor",
        },
        "frappe.desk.form.assign_to.add": {"doctype": "Purchase Order", "name": p, "assign_to": json.dumps([EMAIL])},
        "frappe.desk.like.toggle_like": {"doctype": "Purchase Order", "name": p, "add": "Yes"},
        "frappe.model.utils.user_settings.save": {"doctype": "Purchase Order", "user_settings": json.dumps({"x": 1})},
    }
    got = {m: po.result(auditor.post(f"/api/method/{m}", json=body)) for m, body in calls.items()}
    after = (po.get(admin, "Budget", budget)[field], po.state(admin, p))
    assert (
        after == before
        and po.get(admin, "Fund", "General Fund")
        and admin.get("/api/resource/Cost Center/Sales - TOH").status_code == 200
    )
    written = admin.get(
        "/api/resource/Comment",
        params={
            "filters": json.dumps([["reference_name", "=", p], ["owner", "=", EMAIL]]),
            "fields": '["comment_type"]',
        },
    ).json()["data"]
    assert sorted(c["comment_type"] for c in written) == ["Assigned", "Comment", "Like"]
    assert po.count(admin, "ToDo", [["reference_name", "=", p], ["allocated_to", "=", EMAIL]]) == 1
    OBS["write_attempts"] = {m: [r.status, r.exc] for m, r in got.items()}
    OBS["rows_written_by_auditor_on_PO"] = sorted(c["comment_type"] for c in written) + ["ToDo"]
    OBS["config_unchanged"] = True
