"""keel_erpnext.reader against a fake ERPNext: standard-permission fallback and read-only behaviour."""

from __future__ import annotations

import json

import httpx
import pytest
from test_client import Fake, client  # pyright: ignore[reportImplicitRelativeImport]

from keel_erpnext.reader import ErpReader

KEY = {"parent": "Purchase Order", "role": "Purchase User", "permlevel": 0, "if_owner": 0}
STD = [
    {"name": "std1", "role": "Purchase User", "permlevel": 0, "if_owner": 0, "read": 1, "write": 1, "modified": "x"},
    {"name": "std2", "role": "Purchase Manager", "permlevel": 0, "if_owner": 0, "read": 1, "modified": "x"},
]


def lists(fake: Fake, by_filter: dict[str, list[dict[str, str]]]) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        filters = req.url.params.get("filters", "")
        for needle, rows in by_filter.items():
            if needle in filters:
                return httpx.Response(200, json={"data": rows})
        return httpx.Response(200, json={"data": []})

    fake.on("GET", "/api/resource/Custom DocPerm", handler)


def test_uncustomised_doctype_falls_back_to_standard_rows() -> None:
    fake = Fake()
    lists(fake, {})
    fake.on("GET", "/api/resource/DocType/Purchase Order", httpx.Response(200, json={"data": {"permissions": STD}}))
    with client(fake) as c:
        r = ErpReader(c)
        assert r.find("Custom DocPerm", KEY) == ["standard:std1"]
        row = r.get("Custom DocPerm", "standard:std1")
    assert row["write"] == 1 and row["parent"] == "Purchase Order"
    assert {m.method for m in fake.sent()} == {"GET"}


def test_customised_doctype_never_falls_back() -> None:
    fake = Fake()
    other = json.dumps("Purchase Manager")
    lists(fake, {'["parent", "=", "Purchase Order"]]': [{"name": "c9"}], other: []})
    with client(fake) as c:
        # the role has no custom row, but the doctype has custom rows: the role has no access, whatever DocPerm says
        assert ErpReader(c).find("Custom DocPerm", KEY) == []
    assert not [r for r in fake.sent() if r.url.path.startswith("/api/resource/DocType/")]


def test_count_uses_in_filter_for_lists() -> None:
    fake = Fake()
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params["filters"])
        return httpx.Response(200, json={"data": [{"name": "PO-1"}, {"name": "PO-2"}]})

    fake.on("GET", "/api/resource/Purchase Order", handler)
    with client(fake) as c:
        assert ErpReader(c).count("Purchase Order", {"workflow_state": ["Review", "Hold"]}) == 2
    assert json.loads(seen[0]) == [["workflow_state", "in", ["Review", "Hold"]]]


def test_find_on_a_doctype_that_does_not_exist_yet_is_no_match() -> None:
    import httpx
    from pydantic import SecretStr

    from keel_erpnext import ErpClient, NotFound, PasswordAuth, scratch
    from keel_erpnext.reader import ErpReader

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/api/method/login":
            return httpx.Response(200, json={"message": "Logged In"})
        if path in ("/api/resource/Fund", "/api/resource/DocType/Fund", "/api/resource/Typo"):
            return httpx.Response(404, json={"exc_type": "DoesNotExistError"})
        if path == "/api/resource/DocType/Typo":
            return httpx.Response(200, json={"data": {"name": "Typo"}})  # exists, so its 404 is a real error
        return httpx.Response(500)

    client = ErpClient(scratch("unit.localhost"), PasswordAuth("Administrator", SecretStr("x")),
                       transport=httpx.MockTransport(handler), sleep=lambda _s: None)  # fmt: skip
    reader = ErpReader(client)
    assert reader.find("Fund", {"fund_name": "General Fund"}) == []
    with pytest.raises(NotFound):
        reader.find("Typo", {"name": "x"})
