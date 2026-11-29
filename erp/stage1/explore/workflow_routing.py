import json, sys
sys.path.insert(0, ".")
import probes.conftest as cf
from probes.scratch import exc_type
import subprocess
from contextlib import closing
from probes.scratch import connect, connect_as
import secrets
subprocess.run([str(cf.SCRIPT), cf.CLONE], check=True, capture_output=True, timeout=600)
admin = connect(site=cf.CLONE)
U = {}
for k, e in cf.USERS.items():
    pw = secrets.token_urlsafe(18); admin.put(f"/api/resource/User/{e}", json={"new_password": pw}).raise_for_status(); U[k] = connect_as(e, pw, cf.CLONE)
m = cf.masters.__wrapped__(admin)
def msg(r):
    try: j = r.json()
    except Exception: return r.text[:200]
    sm = j.get("_server_messages")
    if sm: return [json.loads(x).get("message","")[:220] for x in json.loads(sm)]
    return j.get("exception", "")[:220] if "exception" in j else "ok"
def po(c, amount, cc):
    body = {"supplier": m["supplier"], "company": "Town of Harrison", "transaction_date": "2026-12-01", "schedule_date": "2026-12-05",
            "items": [{"item_code": m["item"], "qty": 1, "rate": amount, "schedule_date": "2026-12-05", "cost_center": cc, "expense_account": "5201 - Administrative Expenses - TOH"}]}
    r = c.post("/api/resource/Purchase Order", json=body); print("create", amount, r.status_code, msg(r) if r.status_code != 200 else r.json()["data"]["workflow_state"]); return r.json().get("data")
def act(c, doc, action):
    r = c.post("/api/method/frappe.model.workflow.apply_workflow", json={"doc": json.dumps(doc), "action": action})
    d = r.json().get("message") if r.status_code == 200 else None
    print(f"  {action}: HTTP {r.status_code}", (d["workflow_state"], d["docstatus"]) if d else (exc_type(r), msg(r))); return d or doc
d = po(U["requester"], 3000, "Accounting - TOH")
if d:
    d = act(U["requester"], d, "Submit for Approval")
    act(U["requester"], d, "Approve")
    act(U["finance"], d, "Approve")
    act(U["head"], d, "Approve")

print("=== give approvers Purchase User too (clone only)")
for k, roles in [("head", ["Purchase Manager", "Purchase User"]), ("finance", ["Accounts Manager", "Purchase User"])]:
    admin.put(f"/api/resource/User/{cf.USERS[k]}", json={"roles": [{"role": r} for r in roles]}).raise_for_status()
    pw = secrets.token_urlsafe(18); admin.put(f"/api/resource/User/{cf.USERS[k]}", json={"new_password": pw}).raise_for_status(); U[k] = connect_as(cf.USERS[k], pw, cf.CLONE)
for amount, wrong, right in [(3000, "finance", "head"), (5000, "head", "finance"), (6000, "head", "finance")]:
    d = po(U["requester"], amount, "Accounting - TOH")
    d = act(U["requester"], d, "Submit for Approval")
    print(f"  wrong approver {wrong}:", end=""); act(U[wrong], d, "Approve")
    print(f"  right approver {right}:", end=""); act(U[right], d, "Approve")
