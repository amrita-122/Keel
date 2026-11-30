"""P01 seed: add a few thousand submitted transactions to a SCRATCH clone of Harrison (never live).

Run: erp/stage1/config/run_in_site.sh scratch harrison-big.localhost erp/stage1/config/seed_transactions.py
2000 Journal Entries and 1000 Purchase Invoices on cost centre Main - TOH (no budget), account 5201, explicit
posting dates spread over 2026-01-05..2026-12-20. Refuses to run on harrison.localhost or a non-scratch site.
"""

import datetime as dt
import time

import frappe

if frappe.local.site == "harrison.localhost" or frappe.conf.get("mute_emails") != 1:
    raise SystemExit("refusing: seed only runs on a scratch site with mute_emails=1")

COMPANY, CC, EXP, CASH = "Town of Harrison", "Main - TOH", "5201 - Administrative Expenses - TOH", "1110 - Cash - TOH"
N_JE, N_PI = 2000, 1000
start = dt.date(2026, 1, 5)
t0 = time.time()
for s in ("Probe Supplier",):
    if not frappe.db.exists("Supplier", s):
        frappe.get_doc({"doctype": "Supplier", "supplier_name": s, "supplier_group": "All Supplier Groups"}).insert()
if not frappe.db.exists("Item", "PROBE-SVC"):
    frappe.get_doc(
        {
            "doctype": "Item",
            "item_code": "PROBE-SVC",
            "item_name": "Probe service",
            "item_group": "All Item Groups",
            "is_stock_item": 0,
            "stock_uom": "Nos",
        }
    ).insert()


def day(i: int) -> str:
    return str(start + dt.timedelta(days=i % 349))


for i in range(N_JE):
    amt = 10 + (i % 90)
    frappe.get_doc(
        {
            "doctype": "Journal Entry",
            "company": COMPANY,
            "posting_date": day(i),
            "voucher_type": "Journal Entry",
            "accounts": [
                {"account": EXP, "debit_in_account_currency": amt, "cost_center": CC},
                {"account": CASH, "credit_in_account_currency": amt, "cost_center": CC},
            ],
        }
    ).submit()
    if i % 200 == 199:
        frappe.db.commit()
for i in range(N_PI):
    frappe.get_doc(
        {
            "doctype": "Purchase Invoice",
            "supplier": "Probe Supplier",
            "company": COMPANY,
            "posting_date": day(i),
            "set_posting_time": 1,
            "bill_no": f"SEED-{i:05d}",
            "bill_date": day(i),
            "items": [
                {"item_code": "PROBE-SVC", "qty": 1, "rate": 20 + (i % 50), "cost_center": CC, "expense_account": EXP}
            ],
        }
    ).submit()
    if i % 200 == 199:
        frappe.db.commit()
frappe.db.commit()
print(f"seeded {N_JE} JE + {N_PI} PI in {time.time() - t0:.0f}s; GL Entry rows: {frappe.db.count('GL Entry')}")
