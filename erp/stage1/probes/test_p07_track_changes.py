"""P07 / checklist row 7: is there version history for Budget and Workflow (and the other managed doctypes)?"""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

OBS: dict[str, Any] = {}
FIELD = "action_if_accumulated_monthly_budget_exceeded_on_po"


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P07",
        7,
        "Whether Track Changes can be switched on for Budget and Workflow so version history exists.",
        "Already on by default in v16 for Workflow and Budget (track_changes=1 in the doctype JSON); edits write "
        "Version rows, including allow-on-submit edits of a submitted Budget. Cost Center and the custom Fund "
        "doctype have it off; a Property Setter track_changes=1 (Customize Form) turns it on and later edits get "
        "Version rows. Changes made with frappe.db.set_value (e.g. inside update_cost_center) bypass Version.",
        OBS,
        admin,
    )


def test_workflow_and_budget_track_changes_by_default(admin) -> None:
    meta = {dt: po.get(admin, "DocType", dt)["track_changes"] for dt in ("Workflow", "Budget", "Cost Center", "Fund")}
    assert meta == {"Workflow": 1, "Budget": 1, "Cost Center": 0, "Fund": 0}
    assert len(po.versions_of(admin, "Workflow", po.WORKFLOW)) >= 1
    b = po.budget_for(admin, "Sales - TOH")
    old = po.get(admin, "Budget", b)[FIELD]
    try:
        r = po.result(admin.put(f"/api/resource/Budget/{b}", json={FIELD: "Stop"}))
        assert r.ok
        last = po.versions_of(admin, "Budget", b)[-1]
    finally:
        po.result(admin.put(f"/api/resource/Budget/{b}", json={FIELD: old}))
    assert last == [[FIELD, old, "Stop"]]
    OBS["track_changes_in_meta"] = meta
    OBS["submitted_budget_edit_version"] = last


def test_property_setter_turns_on_cost_center_history(admin) -> None:
    cc = "Sales - TOH"
    assert po.result(admin.put(f"/api/resource/Cost Center/{cc}", json={"disabled": 1})).ok
    before = po.versions_of(admin, "Cost Center", cc)
    ps = po.result(
        admin.post(
            "/api/resource/Property Setter",
            json={
                "doctype_or_field": "DocType",
                "doc_type": "Cost Center",
                "property": "track_changes",
                "value": "1",
                "property_type": "Check",
            },
        )
    )
    assert ps.ok and ps.data
    try:
        assert po.result(admin.put(f"/api/resource/Cost Center/{cc}", json={"disabled": 0})).ok
        after = po.versions_of(admin, "Cost Center", cc)
    finally:
        admin.delete(f"/api/resource/Property Setter/{ps.data['name']}")
    assert before == [] and after == [[["disabled", 1, 0]]]
    OBS["cost_center_versions_before_and_after_property_setter"] = [before, after]
