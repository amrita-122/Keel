"""Step 2.6: build a brand-new EMPTY scratch site from a spec (brief §18 stage 2 "done when"; Phase 2 acceptance
criteria 1-3), then scenario: purchase-order routing on `net_total`.

The site `keel-empty.localhost` is created by erp/stage1/new_empty_site.sh at the start of the module (any earlier
site of that name is dropped) and left in place afterwards for inspection. Spec: specs/empty-site.yaml (synthetic,
written by Claude). Keel's data goes to a throwaway database (conftest `sessions`). Tests run in file order and
build on each other.
"""

from __future__ import annotations

import json
import secrets
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from conftest import REPO, _scratch_password  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
from sqlalchemy.orm import Session, sessionmaker

from keel_config.apply import apply_run, approve, save_plan
from keel_config.db import Operation, OpState, RunStatus
from keel_config.plan import Action, Plan, compute_plan, resolve_implementation
from keel_config.undo import NotReversible, undo_run
from keel_erpnext import ErpClient, PasswordAuth, scratch
from keel_erpnext.mapping import map_requirements
from keel_erpnext.reader import ErpReader
from keel_erpnext.rules import SETUP_WIZARD
from keel_spec import load_spec, requirements_hash
from keel_spec.models import Spec

pytestmark = pytest.mark.integration
SITE = "keel-empty.localhost"
SPEC = Path(__file__).resolve().parent / "specs" / "empty-site.yaml"
SCRIPT = REPO / "erp" / "stage1" / "new_empty_site.sh"
COMPANY, ABBR = "Keel Test Village", "KTV"
DATE, DUE = "2026-12-01", "2026-12-05"  # explicit, inside FY 2026 (CLAUDE.md: never "today")
RUNS: dict[str, Any] = {}


@pytest.fixture(scope="module")
def erp() -> Iterator[ErpClient]:
    """Overrides the session-wide `erp` (scratch-test.localhost): this module works on its own new empty site."""
    target = scratch(SITE)  # guard before the script runs or credentials are read
    subprocess.run([str(SCRIPT), target.site], check=True, capture_output=True, timeout=600)
    with ErpClient(target, PasswordAuth("Administrator", _scratch_password())) as client:
        yield client


@pytest.fixture(scope="module")
def spec(sessions: sessionmaker[Session]) -> Spec:
    sp = load_spec(SPEC)
    approve(sessions, sp, approved_by="integration-test")
    return sp


def make_plan(spec: Spec, client: ErpClient) -> Plan:
    """What `python -m keel_config plan` does, without the CLI."""
    mapping = map_requirements(spec.requirements)
    return compute_plan(
        resolve_implementation(spec, mapping.objects),
        ErpReader(client),
        site=SITE,
        requirements_hash=requirements_hash(spec),
        unsupported=mapping.unsupported,
        protected_roles=mapping.protected_roles,
        setup=mapping.setup,
        setup_gap=mapping.setup_gap,
    )


def apply(sessions: sessionmaker[Session], plan: Plan, spec: Spec, client: ErpClient) -> tuple[Any, RunStatus]:
    run_id = save_plan(sessions, plan, spec)
    return run_id, apply_run(sessions, run_id, spec=spec, client=client, owner="integration-test")


def ops(sessions: sessionmaker[Session], run_id: Any) -> list[Operation]:
    with sessions() as s:
        return list(s.scalars(sa.select(Operation).where(Operation.run_id == run_id).order_by(Operation.step)))


def count(client: ErpClient, doctype: str) -> int:
    return int(client.call_read("frappe.client.get_count", doctype=doctype))


# ---------------------------------------------------------------- acceptance 1-3


def test_empty_site_is_set_up_by_the_wizard_alone(erp: ErpClient, sessions: sessionmaker[Session], spec: Spec) -> None:
    assert erp.get_doc("System Settings", "System Settings")["setup_complete"] == 0
    users_before = sorted(u["name"] for u in erp.get_list("User", fields=("name",)))
    plan = make_plan(spec, erp)
    assert [(i.keel_id, i.action, i.via) for i in plan.items] == [("erp-company", Action.CREATE, SETUP_WIZARD)]
    run_id, status = apply(sessions, plan, spec, erp)
    RUNS["setup"] = run_id
    assert status is RunStatus.APPLIED
    company = erp.get_doc("Company", COMPANY)
    assert (company["abbr"], company["default_currency"], company["chart_of_accounts"]) == (
        ABBR, "CAD", "Standard with Numbers")  # fmt: skip
    assert erp.get_doc("System Settings", "System Settings")["time_zone"] == "America/Toronto"
    assert sorted(u["name"] for u in erp.get_list("User", fields=("name",))) == users_before  # no user created


def test_full_build_then_the_diff_is_empty(erp: ErpClient, sessions: sessionmaker[Session], spec: Spec) -> None:
    """Acceptance 1: after apply, the read-only diff against the same spec is empty."""
    plan = make_plan(spec, erp)
    assert not plan.blocked
    by_id = {i.keel_id: i.action for i in plan.items}
    assert by_id["erp-company"] is Action.NONE and by_id["fy-2026"] is Action.NONE  # made by the wizard
    assert plan.changes
    run_id, status = apply(sessions, plan, spec, erp)
    RUNS["build"] = run_id
    assert status is RunStatus.APPLIED
    assert {o.state for o in ops(sessions, run_id)} == {OpState.APPLIED}
    after = make_plan(spec, erp)
    assert after.changes == () and after.counts()["none"] == len(after.items)


def test_second_apply_makes_zero_writes(erp: ErpClient, sessions: sessionmaker[Session], spec: Spec) -> None:
    """Acceptance 2: counted from the operations log and from ERPNext's Version rows."""
    versions = count(erp, "Version")
    run_id, status = apply(sessions, make_plan(spec, erp), spec, erp)
    assert status is RunStatus.APPLIED
    assert ops(sessions, run_id) == []
    assert count(erp, "Version") == versions


def test_conflicting_edit_is_detected_not_overwritten(
    erp: ErpClient, sessions: sessionmaker[Session], spec: Spec
) -> None:
    """Acceptance 3: another session edits the record between plan and apply. The change is an allow-on-submit field
    of a submitted Budget, so apply makes a plain compare-and-set update (not revise_budget)."""
    from keel_spec.models import OverrunAction

    req = spec.requirements
    budgets = tuple(
        b.model_copy(update={"annual_overrun": OverrunAction.WARN}) if b.id == "budget-parks-2026" else b
        for b in req.budgets
    )
    v2 = spec.model_copy(update={"spec_version": 2, "requirements": req.model_copy(update={"budgets": budgets})})
    approve(sessions, v2, approved_by="integration-test")
    plan = make_plan(v2, erp)
    field = "action_if_annual_budget_exceeded_on_po"
    assert [(i.keel_id, i.action, i.via) for i in plan.changes] == [("budget-parks-2026", Action.UPDATE, None)]
    assert plan.changes[0].desired[field] == "Warn"
    name = plan.changes[0].name
    assert name is not None
    stored = erp.get_doc("Budget", name)
    erp.update("Budget", name, {field: "Ignore"}, expected_modified=stored["modified"])  # the other session
    run_id, status = apply(sessions, plan, v2, erp)
    assert status is RunStatus.NEEDS_HUMAN
    (op,) = ops(sessions, run_id)
    assert op.state is OpState.FAILED and op.error.startswith("conflict:")
    after = erp.get_doc("Budget", name)
    assert (after[field], after["action_if_annual_budget_exceeded"]) == ("Ignore", "Stop")  # nothing overwritten
    erp.update("Budget", name, {field: "Stop"}, expected_modified=after["modified"])  # restore
    assert make_plan(spec, erp).changes == ()


def test_setup_run_cannot_be_undone(erp: ErpClient, sessions: sessionmaker[Session]) -> None:
    with pytest.raises(NotReversible, match="setup wizard"):
        undo_run(sessions, RUNS["setup"], client=erp, owner="integration-test")


# ---------------------------------------------------------------- scenario: routing on net_total


def _result(r: httpx.Response) -> tuple[int, str | None]:
    try:
        return r.status_code, r.json().get("exc_type")
    except ValueError:
        return r.status_code, None


@pytest.fixture(scope="module")
def people(erp: ErpClient) -> Iterator[dict[str, httpx.Client]]:
    """Test users on the empty site only, each with one Keel role plus Purchase User for the supporting records (the
    plan's reported note: Keel does not manage those). Random passwords held in memory only."""
    target = erp.target
    admin = httpx.Client(base_url=target.base_url, headers={"Host": SITE}, timeout=60)
    login = admin.post(
        "/api/method/login", data={"usr": "Administrator", "pwd": _scratch_password().get_secret_value()}
    )
    assert login.status_code == 200, "Administrator login failed"
    clients: dict[str, httpx.Client] = {"admin": admin}
    for key, role in (("requester", "KTV Requester"), ("supervisor", "KTV Supervisor"), ("treasurer", "KTV Treasurer")):
        email, pw = f"{key}@ktv.example", secrets.token_urlsafe(18)
        if admin.get(f"/api/resource/User/{email}").status_code == 404:
            r = admin.post("/api/resource/User", json={"email": email, "first_name": key.title(),
                           "send_welcome_email": 0, "roles": [{"role": role}, {"role": "Purchase User"}]})  # fmt: skip
            assert r.status_code == 200, _result(r)
        assert admin.put(f"/api/resource/User/{email}", json={"new_password": pw}).status_code == 200
        c = httpx.Client(base_url=target.base_url, headers={"Host": SITE}, timeout=60)
        assert c.post("/api/method/login", data={"usr": email, "pwd": pw}).status_code == 200
        clients[key] = c
    for body in (
        {"doctype": "Supplier", "supplier_name": "KTV Supplier", "supplier_group": "All Supplier Groups"},
        {"doctype": "Item", "item_code": "KTV-SVC", "item_name": "Service", "item_group": "All Item Groups",
         "is_stock_item": 0, "stock_uom": "Nos"},
    ):  # fmt: skip
        name = body.get("supplier_name") or body["item_code"]
        if admin.get(f"/api/resource/{body['doctype']}/{name}").status_code == 404:
            r = admin.post(f"/api/resource/{body['doctype']}", json=body)
            assert r.status_code == 200, _result(r)
    yield clients
    for c in clients.values():
        c.close()


def _pending_po(people: dict[str, httpx.Client], net: float) -> dict[str, Any]:
    """A PO with 13 % tax on net total, created and submitted for approval by the requester."""
    body = {
        "supplier": "KTV Supplier",
        "company": COMPANY,
        "transaction_date": DATE,
        "schedule_date": DUE,
        "items": [{"item_code": "KTV-SVC", "qty": 1, "rate": net, "schedule_date": DUE,
                   "cost_center": f"Parks - {ABBR}", "expense_account": f"5910 - Parks supplies - {ABBR}"}],
        "taxes": [{"charge_type": "On Net Total", "account_head": f"HST - {ABBR}", "rate": 13,
                   "description": "HST", "category": "Total", "add_deduct_tax": "Add"}],
    }  # fmt: skip
    r = people["requester"].post("/api/resource/Purchase Order", json=body)
    assert r.status_code == 200, _result(r)
    name = r.json()["data"]["name"]
    assert _act(people, "requester", name, "Submit for Approval") == (200, None)
    return _po(people, name)


def _po(people: dict[str, httpx.Client], name: str) -> dict[str, Any]:
    r = people["admin"].get(f"/api/resource/Purchase Order/{name}")
    assert r.status_code == 200
    return r.json()["data"]


def _act(people: dict[str, httpx.Client], who: str, name: str, action: str) -> tuple[int, str | None]:
    doc = _po(people, name)
    r = people[who].post("/api/method/frappe.model.workflow.apply_workflow",
                         json={"doc": json.dumps(doc), "action": action})  # fmt: skip
    return _result(r)


def test_po_routes_on_net_total_not_grand_total(people: dict[str, httpx.Client]) -> None:
    """The rule says `amount_includes_tax: false`, tier 1 up to 4500.00, no higher-tier approval. A PO of 4400.00
    net (4972.00 with tax) must go to the supervisor: under grand_total routing it would go to the treasurer."""
    po = _pending_po(people, 4400)
    assert (po["net_total"], po["grand_total"], po["workflow_state"]) == (4400, 4972, "Pending")
    assert _act(people, "treasurer", po["name"], "Approve") == (417, "WorkflowTransitionError")
    assert _po(people, po["name"])["workflow_state"] == "Pending"
    assert _act(people, "supervisor", po["name"], "Approve") == (200, None)
    done = _po(people, po["name"])
    assert (done["workflow_state"], done["docstatus"]) == ("Approved", 1)


def test_po_above_the_net_limit_goes_to_the_treasurer(people: dict[str, httpx.Client]) -> None:
    po = _pending_po(people, 4600)  # 5198.00 with tax
    assert _act(people, "supervisor", po["name"], "Approve") == (417, "WorkflowTransitionError")
    assert _act(people, "treasurer", po["name"], "Approve") == (200, None)
    assert _po(people, po["name"])["workflow_state"] == "Approved"
