"""P22 / checklist row 22 (A-12): §9 expected outcomes on a fresh clone of live Harrison."""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

OBS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P22",
        22,
        "How a below-threshold PO reaches approved; whether zero or negative amounts are rejected on a "
        "PO; which setting governs duplicate supplier invoices.",
        "Below threshold: a person with the lower-tier role must press Approve (P09); v16 Workflow and Workflow "
        "Transition have no auto-transition field (transition_tasks run on a transition, they do not start one). "
        "Amounts: rate 0 is accepted and can be approved (grand total 0); negative rate or qty is rejected "
        "('Grand Total must be >= 0.0'); qty 0 is rejected (InvalidQtyError). Duplicate supplier invoices: Accounts "
        "Settings `check_supplier_invoice_uniqueness`, 0 on live, so the same bill_no is accepted twice; with 1 the "
        "second is rejected.",
        OBS,
        admin,
    )


def test_po_amounts(admin, cfg_users) -> None:
    u, item, sup = cfg_users
    out: dict[str, Any] = {}
    for label, qty, rate in [("rate 0", 1, 0), ("rate -100", 1, -100), ("qty 0", 0, 100), ("qty -1", -1, 100)]:
        r = po.result(
            u["requester"].post(
                "/api/resource/Purchase Order",
                json={
                    "supplier": sup,
                    "company": po.COMPANY,
                    "transaction_date": po.DATE,
                    "schedule_date": po.DUE,
                    "items": [
                        {
                            "item_code": item,
                            "qty": qty,
                            "rate": rate,
                            "schedule_date": po.DUE,
                            "cost_center": po.NO_BUDGET_CC,
                            "expense_account": po.EXPENSE,
                        }
                    ],
                },
            )
        )
        out[label] = [r.status, r.exc, r.messages[:1]]
        if label == "rate 0":
            assert r.ok and r.data
            assert po.act(u["requester"], admin, r.data["name"], "Submit for Approval").ok
            assert po.act(u["head"], admin, r.data["name"], "Approve").ok
            out[label].append(po.state(admin, r.data["name"]))
    assert out["rate 0"][-1] == ("Approved", 1, 0.0)
    assert out["rate -100"][:2] == [417, "ValidationError"] and out["qty -1"][:2] == [417, "ValidationError"]
    assert out["qty 0"][:2] == [417, "InvalidQtyError"]
    OBS["po_amounts"] = out


def test_duplicate_supplier_invoice(admin, cfg_users) -> None:
    _, item, sup = cfg_users
    settings = "/api/resource/Accounts Settings/Accounts Settings"
    live_value = po.get(admin, "Accounts Settings", "Accounts Settings")["check_supplier_invoice_uniqueness"]

    def invoice(bill: str) -> po.Result:
        return po.result(
            admin.post(
                "/api/resource/Purchase Invoice",
                json={
                    "supplier": sup,
                    "company": po.COMPANY,
                    "posting_date": po.DATE,
                    "set_posting_time": 1,
                    "bill_no": bill,
                    "bill_date": po.DATE,
                    "docstatus": 1,
                    "items": [
                        {
                            "item_code": item,
                            "qty": 1,
                            "rate": 100,
                            "cost_center": po.NO_BUDGET_CC,
                            "expense_account": po.EXPENSE,
                        }
                    ],
                },
            )
        )

    first, second = invoice("P22-A"), invoice("P22-A")
    try:
        assert po.result(admin.put(settings, json={"check_supplier_invoice_uniqueness": 1})).ok
        third, other = invoice("P22-A"), invoice("P22-B")
    finally:
        po.result(admin.put(settings, json={"check_supplier_invoice_uniqueness": live_value}))
    assert live_value == 0 and first.ok and second.ok
    assert third.exc == "ValidationError" and "Supplier Invoice No exists" in third.messages[0] and other.ok
    OBS["duplicate_invoice"] = {
        "live_setting": live_value,
        "same_bill_twice_setting_0": [first.status, second.status],
        "same_bill_setting_1": [third.status, third.exc, third.messages[:1]],
        "new_bill": other.status,
    }
