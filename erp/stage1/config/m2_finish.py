"""One-off: finish Harrison M2 config on the LIVE site at Amrita's request (2026-11-29).

Run inside the live backend container with `bench --site harrison.localhost execute`. Every step checks
current state first, so a re-run changes nothing. All changes are committed together or rolled back.
Values chosen by Claude are kept minimal: Amrita's own fund name, standard ERPNext roles, and the
planted $5,000 threshold from the brief. Her approval matrix (M3) decides any further tiers.
"""

import frappe

REQUESTER, LOWER, HIGHER = "Purchase User", "Purchase Manager", "Accounts Manager"
# Approvers also need Purchase User: in v16, Accounts Manager has no Purchase Order access and Purchase Manager
# cannot read Item, so apply_workflow fails for them with PermissionError (probe on clone, 2026-11-29).
USERS = [
    ("requester@harrison.example", "Harrison", "Requester", [REQUESTER]),
    ("dept.head@harrison.example", "Department", "Head", [LOWER, REQUESTER]),
    ("finance@harrison.example", "Finance", "Manager", [HIGHER, REQUESTER]),
]
done: list[str] = []


def _fund_doctype() -> None:
    if frappe.db.exists("Accounting Dimension", "General Fund"):
        frappe.delete_doc("Accounting Dimension", "General Fund")
        done.append("deleted Accounting Dimension 'General Fund'")
    if frappe.db.exists("DocType", "General Fund"):
        if frappe.db.count("General Fund"):
            frappe.throw("DocType 'General Fund' has records; not deleting")
        frappe.delete_doc("DocType", "General Fund")
        done.append("deleted DocType 'General Fund' (0 records)")
    if not frappe.db.exists("DocType", "Fund"):
        perms = [
            {"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1},
            {"role": "Accounts Manager", "read": 1, "write": 1, "create": 1, "delete": 1, "report": 1},
        ]
        perms += [{"role": r, "read": 1, "report": 1} for r in ("Accounts User", REQUESTER, LOWER)]
        frappe.get_doc(
            {
                "doctype": "DocType",
                "name": "Fund",
                "module": "Accounts",
                "custom": 1,
                "autoname": "field:fund_name",
                "naming_rule": "By fieldname",
                "title_field": "fund_name",
                "fields": [
                    {
                        "fieldname": "fund_name",
                        "label": "Fund Name",
                        "fieldtype": "Data",
                        "reqd": 1,
                        "unique": 1,
                        "in_list_view": 1,
                    }
                ],
                "permissions": perms,
            }
        ).insert()
        done.append("created DocType 'Fund' (field fund_name, named by it)")
    _repair_fund_doctype()
    if not frappe.db.exists("Fund", "General Fund"):
        frappe.get_doc({"doctype": "Fund", "fund_name": "General Fund"}).insert()
        done.append("created Fund 'General Fund'")
    if not frappe.db.exists("Accounting Dimension", {"document_type": "Fund"}):
        frappe.get_doc({"doctype": "Accounting Dimension", "document_type": "Fund", "label": "Fund"}).insert()
        done.append("created Accounting Dimension 'Fund'")


def _repair_fund_doctype() -> None:
    """Amrita's Fund (2026-11-28) has its name field stored as `section_break_ni9e` and autoname `fund_name`
    (a field that does not exist), so records got random ids. Add `fund_name`, name by it, drop the old field,
    and re-create hash-named records under their real names. Only safe while nothing links to a Fund."""
    dt = frappe.get_doc("DocType", "Fund")
    has_name_field = any(f.fieldname == "fund_name" for f in dt.fields)
    if dt.autoname == "field:fund_name" and has_name_field:
        return
    old = [f.fieldname for f in dt.fields if f.fieldname != "fund_name"]
    values = {r.name: r.get("section_break_ni9e") for r in frappe.get_all("Fund", fields=["*"])}
    for link_dt in frappe.get_all(
        "Custom Field", filters={"options": "Fund", "fieldtype": "Link"}, fields=["dt", "fieldname"]
    ):
        if frappe.db.table_exists(link_dt.dt) and frappe.db.exists(link_dt.dt, {link_dt.fieldname: ["is", "set"]}):
            frappe.throw(f"{link_dt.dt}.{link_dt.fieldname} already links to a Fund; not renaming funds")
    if not has_name_field:
        dt.append(
            "fields",
            {
                "fieldname": "fund_name",
                "label": "Fund Name",
                "fieldtype": "Data",
                "reqd": 1,
                "unique": 1,
                "in_list_view": 1,
            },
        )
    dt.fields = [f for f in dt.fields if f.fieldname == "fund_name"]
    for i, f in enumerate(dt.fields, 1):
        f.idx = i
    dt.autoname, dt.naming_rule, dt.title_field = "field:fund_name", "By fieldname", "fund_name"
    dt.save()
    done.append(f"repaired DocType 'Fund': added fund_name, named by it, removed {old}")
    for name, value in values.items():
        frappe.delete_doc("Fund", name)
        if value and not frappe.db.exists("Fund", value):
            frappe.get_doc({"doctype": "Fund", "fund_name": value}).insert()
        done.append(f"re-created Fund {name!r} as {value!r}")


def _users() -> None:
    for email, first, last, roles in USERS:
        if not frappe.db.exists("User", email):
            u = frappe.get_doc(
                {
                    "doctype": "User",
                    "email": email,
                    "first_name": first,
                    "last_name": last,
                    "user_type": "System User",
                    "send_welcome_email": 0,
                    "enabled": 1,
                }
            )
            u.insert()
            done.append(f"created User {email} (no password set)")
        u = frappe.get_doc("User", email)
        missing = [r for r in roles if r not in {x.role for x in u.roles}]
        if missing:
            u.add_roles(*missing)
            done.append(f"gave {email} roles {missing}")


def _workflow() -> None:
    if frappe.db.count("Purchase Order"):
        frappe.throw("Purchase Orders exist; changing the workflow would strand them. Stopping.")
    if not frappe.db.exists("Workflow Action Master", "Submit for Approval"):
        frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": "Submit for Approval"}).insert()
        done.append("created Workflow Action 'Submit for Approval'")
    wf = frappe.get_doc("Workflow", "PO order")
    send = 1 if any(s.send_email for s in wf.states) else 0  # keep Amrita's choice
    states = [("Draft", "0", REQUESTER), ("Pending", "0", LOWER), ("Approved", "1", HIGHER), ("Rejected", "0", LOWER)]
    transitions = [
        ("Draft", "Submit for Approval", "Pending", REQUESTER, None),
        ("Pending", "Approve", "Approved", LOWER, "doc.grand_total < 5000"),
        ("Pending", "Approve", "Approved", HIGHER, "doc.grand_total >= 5000"),
        ("Pending", "Reject", "Rejected", LOWER, None),
        ("Pending", "Reject", "Rejected", HIGHER, None),
    ]
    want_s = [(s, d, r) for s, d, r in states]
    have_s = [(s.state, str(s.doc_status), s.allow_edit) for s in wf.states]
    want_t = [(a, b, c, d, e or None) for a, b, c, d, e in transitions]
    have_t = [(t.state, t.action, t.next_state, t.allowed, t.condition or None) for t in wf.transitions]
    if have_s == want_s and have_t == want_t:
        return
    wf.set("states", [{"state": s, "doc_status": d, "allow_edit": r, "send_email": send} for s, d, r in states])
    wf.set(
        "transitions",
        [{"state": a, "action": b, "next_state": c, "allowed": d, "condition": e} for a, b, c, d, e in transitions],
    )
    wf.save()  # Document.save checks `modified` (stale-save rejection, stage-1 row 3)
    done.append("updated Workflow 'PO order': 4 states, 5 transitions")


def run() -> None:
    try:
        _fund_doctype()
        _users()
        _workflow()
        frappe.db.commit()
    except Exception:
        frappe.db.rollback()
        print("ROLLED BACK, nothing changed")
        raise
    print("\n".join(done) or "nothing to change")
