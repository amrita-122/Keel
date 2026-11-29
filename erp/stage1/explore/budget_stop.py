import sys, json; sys.path.insert(0, ".")
exec(open("explore/workflow_routing.py").read().split("d = po(U[\"requester\"], 3000")[0])
for k, roles in [("head", ["Purchase Manager", "Purchase User"]), ("finance", ["Accounts Manager", "Purchase User"])]:
    admin.put(f"/api/resource/User/{cf.USERS[k]}", json={"roles": [{"role": r} for r in roles]}).raise_for_status()
    pw = secrets.token_urlsafe(18); admin.put(f"/api/resource/User/{cf.USERS[k]}", json={"new_password": pw}).raise_for_status(); U[k] = connect_as(cf.USERS[k], pw, cf.CLONE)
el0 = admin.get("/api/method/frappe.client.get_count", params={"doctype": "Error Log"}).json()["message"]
print("=== PO 6000 on Human Resource (budget 5000, PO check now ON)")
d = po(U["requester"], 6000, "Human Resource - TOH"); d = act(U["requester"], d, "Submit for Approval"); act(U["finance"], d, "Approve")
cur = admin.get(f"/api/resource/Purchase Order/{d['name']}").json()["data"]; print("  after: state", cur["workflow_state"], "docstatus", cur["docstatus"])
el1 = admin.get("/api/method/frappe.client.get_count", params={"doctype": "Error Log"}).json()["message"]; print("  Error Log rows added:", el1 - el0)
print("=== PO 4000 on Human Resource (under budget)")
d = po(U["requester"], 4000, "Human Resource - TOH"); d = act(U["requester"], d, "Submit for Approval"); act(U["head"], d, "Approve")
print("=== Material Request 3000 more on Human Resource (4000 committed, budget 5000)")
r = U["requester"].post("/api/resource/Material Request", json={"material_request_type": "Purchase", "company": "Town of Harrison", "transaction_date": "2026-12-01", "schedule_date": "2026-12-05",
    "items": [{"item_code": m["item"], "qty": 1, "rate": 3000, "schedule_date": "2026-12-05", "cost_center": "Human Resource - TOH", "expense_account": "5201 - Administrative Expenses - TOH", "uom": "Nos", "conversion_factor": 1}], "docstatus": 1})
print("  MR submit:", r.status_code, exc_type(r), msg(r))
print("=== Budget against Fund?")
r = admin.post("/api/resource/Budget", json={"budget_against": "Fund", "company": "Town of Harrison", "fund": "General Fund", "account": "5201 - Administrative Expenses - TOH", "from_fiscal_year": "2026", "to_fiscal_year": "2026", "budget_amount": 1000})
print("  create:", r.status_code, exc_type(r), msg(r) if r.status_code != 200 else r.json()["data"]["name"])
