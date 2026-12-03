"""keel_erpnext against a real scratch site (Frappe 16.55.1 / ERPNext 16.53.0). Every test cleans up after itself."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest

from keel_erpnext import Conflict, ErpClient, NotFound, ReadBackMismatch, ValidationFailed

pytestmark = pytest.mark.integration


@pytest.fixture
def todo(erp: ErpClient) -> Iterator[dict[str, str]]:
    doc = erp.insert("ToDo", {"description": "keel-it original"})
    yield doc
    current = erp.get_doc("ToDo", doc["name"])
    erp.delete("ToDo", doc["name"], expected_modified=current["modified"])


def test_versions(erp: ErpClient) -> None:
    v = erp.versions()
    assert v["frappe"] == "16.55.1" and v["erpnext"] == "16.53.0"


def test_compare_and_set(erp: ErpClient, todo: dict[str, str]) -> None:
    first = erp.update("ToDo", todo["name"], {"description": "keel-it first"}, expected_modified=todo["modified"])
    with pytest.raises(Conflict) as e:
        erp.update("ToDo", todo["name"], {"description": "keel-it stale"}, expected_modified=todo["modified"])
    assert e.value.status == 417 and e.value.exc_type == "TimestampMismatchError"
    assert erp.get_doc("ToDo", todo["name"])["description"] == "keel-it first"  # nothing overwritten
    erp.update("ToDo", todo["name"], {"description": "keel-it fresh"}, expected_modified=first["modified"])


def test_delete_compare_and_set(erp: ErpClient, todo: dict[str, str]) -> None:
    erp.update("ToDo", todo["name"], {"description": "keel-it moved"}, expected_modified=todo["modified"])
    with pytest.raises(Conflict):
        erp.delete("ToDo", todo["name"], expected_modified=todo["modified"])
    assert erp.get_doc("ToDo", todo["name"])["name"] == todo["name"]


def test_not_found_and_validation(erp: ErpClient) -> None:
    with pytest.raises(NotFound):
        erp.get_doc("ToDo", "keel-it-does-not-exist")
    with pytest.raises(ValidationFailed):
        erp.insert("ToDo", {"description": "keel-it bad", "status": "NotAStatus"})


def test_child_table_with_fabricated_row_id(erp: ErpClient) -> None:
    """Stage-1 gotcha check: whatever ERPNext does with a stale row id, Keel either sees the rows it asked for or
    raises ReadBackMismatch. It never reports success while the stored rows differ."""
    contact = erp.insert("Contact", {"first_name": "Keel IT", "email_ids": [{"email_id": "a@example.invalid"}]})
    try:
        want = [{"name": "fabricated-row", "email_id": "b@example.invalid"}]
        try:
            stored = erp.update("Contact", contact["name"], {"email_ids": want}, expected_modified=contact["modified"])
            assert [r["email_id"] for r in stored["email_ids"]] == ["b@example.invalid"]
        except ReadBackMismatch as e:
            assert e.fields == ["email_ids"]
    finally:
        current = erp.get_doc("Contact", contact["name"])
        erp.delete("Contact", contact["name"], expected_modified=current["modified"])


def test_rest_list_default_is_20_and_paging_gets_all(erp: ErpClient) -> None:
    made = [erp.insert("ToDo", {"description": f"keel-it page {i:02d}"}) for i in range(25)]
    try:
        flt = [["description", "like", "keel-it page %"]]
        raw = erp._http.get("/api/resource/ToDo", params={"filters": json.dumps(flt)})  # pyright: ignore[reportPrivateUsage]
        assert len(raw.json()["data"]) == 20  # Frappe's REST default page (frappe/api/v1.py)
        paged = erp.get_list("ToDo", filters=flt, page_size=7)
        assert sorted(r["name"] for r in paged) == sorted(d["name"] for d in made)
    finally:
        for d in made:
            current = erp.get_doc("ToDo", d["name"])
            erp.delete("ToDo", d["name"], expected_modified=current["modified"])
