"""One-off: D-14 fix on the LIVE site, approved by Amrita on 2026-11-29 ("fix it on live").

Every submitted Harrison budget has `action_if_annual_budget_exceeded_on_po = Stop` but
`applicable_on_purchase_order = 0` and `applicable_on_material_request = 0`, so no PO or MR is ever checked
(stage1-findings row 10). The checkboxes are not allow_on_submit, so each budget is revised with ERPNext's own
`revise_budget` (the "Revise Budget" button in v16: cancel the old one, insert a draft copy with `revision_of`),
the two checkboxes are turned on, and the copy is submitted. Amounts, accounts, distribution and the actions
Amrita chose (annual Stop, monthly Warn) are copied unchanged. budget.py:175 requires actual expenses on when
PO or MR is on; it already is on all of them.

Run with `erp/stage1/config/run_in_site.sh <live|scratch> <site> erp/stage1/config/d14_budget_checks.py`
(copies the file into the backend container and runs it with frappe connected to <site>). A second run changes nothing.
All changes are committed together or rolled back (no DDL here, so rollback is complete).
"""

import frappe
from erpnext.accounts.doctype.budget.budget import revise_budget

done: list[str] = []


def _fix() -> None:
    todo = frappe.get_all(
        "Budget",
        filters={"docstatus": 1, "company": "Town of Harrison"},
        fields=[
            "name",
            "applicable_on_material_request",
            "applicable_on_purchase_order",
            "applicable_on_booking_actual_expenses",
        ],
        order_by="name",
    )
    for b in todo:
        if b.applicable_on_material_request and b.applicable_on_purchase_order:
            continue
        if not b.applicable_on_booking_actual_expenses:
            frappe.throw(
                f"{b.name}: actual-expense check is off; not changing a budget Amrita did not set up like the others"
            )
        old = frappe.get_doc("Budget", b.name)
        keep = {
            f: old.get(f)
            for f in (
                "budget_against",
                "cost_center",
                "account",
                "budget_amount",
                "from_fiscal_year",
                "to_fiscal_year",
                "distribution_frequency",
                "action_if_annual_budget_exceeded_on_mr",
                "action_if_accumulated_monthly_budget_exceeded_on_mr",
                "action_if_annual_budget_exceeded_on_po",
                "action_if_accumulated_monthly_budget_exceeded_on_po",
                "action_if_annual_budget_exceeded",
                "action_if_accumulated_monthly_budget_exceeded",
            )
        }
        new = frappe.get_doc("Budget", revise_budget(b.name))
        new.applicable_on_material_request = 1
        new.applicable_on_purchase_order = 1
        new.submit()
        changed = {f: (v, new.get(f)) for f, v in keep.items() if new.get(f) != v}
        if changed:
            frappe.throw(f"{new.name}: revise changed {changed}; rolling back")
        done.append(
            f"{b.name} cancelled -> {new.name} submitted (MR + PO checks on; {new.cost_center}, "
            f"{new.account}, {new.budget_amount})"
        )


def run() -> None:
    try:
        _fix()
        frappe.db.commit()
    except Exception:
        frappe.db.rollback()
        print("ROLLED BACK, nothing changed")
        raise
    print("\n".join(done) or "nothing to change")


run()
