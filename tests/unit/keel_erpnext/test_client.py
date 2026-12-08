"""keel_erpnext unit tests against a fake ERPNext (httpx.MockTransport). No network."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from keel_erpnext import (
    AlreadyExists,
    Conflict,
    ErpClient,
    NotFound,
    PasswordAuth,
    PermissionDenied,
    Precondition,
    ReadBackMismatch,
    ScratchTarget,
    ServerError,
    TargetRefused,
    TokenAuth,
    Transport,
    UnexpectedResponse,
    ValidationFailed,
    WriteRefused,
    scratch,
)

PASSWORD = "pw-should-never-appear-7f3a"
SECRET = "secret-should-never-appear-91c2"
Handler = Callable[[httpx.Request], httpx.Response]


class Fake:
    """Records every request; `routes` maps (METHOD, path) to a queue of responses or a handler."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.routes: dict[tuple[str, str], list[httpx.Response | Handler]] = {}

    def on(self, method: str, path: str, *responses: httpx.Response | Handler) -> None:
        self.routes.setdefault((method, path), []).extend(responses)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/api/method/login":
            return httpx.Response(200, json={"message": "Logged In"})
        queue = self.routes.get((request.method, request.url.path))
        if not queue:
            return httpx.Response(599, json={"exc_type": "NoRouteInFake"})
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        return item(request) if callable(item) else item

    def sent(self, method: str | None = None) -> list[httpx.Request]:
        return [
            r for r in self.requests if r.url.path != "/api/method/login" and (method is None or r.method == method)
        ]


def client(fake: Fake, auth: PasswordAuth | TokenAuth | None = None, **kw: Any) -> ErpClient:
    return ErpClient(
        scratch("unit.localhost"),
        auth or PasswordAuth("Administrator", SecretStr(PASSWORD)),
        transport=httpx.MockTransport(fake),
        sleep=lambda _s: None,
        **kw,
    )


def err(status: int, exc_type: str | None = None, message: str | None = None) -> httpx.Response:
    body: dict[str, Any] = {}
    if exc_type:
        body["exc_type"] = exc_type
    if message:
        body["_server_messages"] = json.dumps([json.dumps({"message": message})])
    return httpx.Response(status, json=body)


def doc(**fields: Any) -> httpx.Response:
    return httpx.Response(200, json={"data": fields})


TODO = "/api/resource/ToDo/T-1"

# ---------------------------------------------------------------- target guard


@pytest.mark.parametrize(
    ("base_url", "site"),
    [
        ("http://127.0.0.1:8080", "x.localhost"),  # live bench port
        ("http://127.0.0.1", "x.localhost"),  # default port
        ("https://127.0.0.1:8081", "x.localhost"),
        ("http://192.168.1.10:8081", "x.localhost"),
        ("http://erp.example.com:8081", "x.localhost"),
        ("http://127.0.0.1:8081/api", "x.localhost"),
        ("http://user:pw@127.0.0.1:8081", "x.localhost"),
        ("http://127.0.0.1:8081", "harrison.localhost"),  # live site name
        ("http://127.0.0.1:8081", "erp.example.com"),
        ("http://127.0.0.1:8081", "a/b.localhost"),
    ],
)
def test_target_refused(base_url: str, site: str) -> None:
    with pytest.raises(TargetRefused):
        ScratchTarget(base_url=base_url, site=site)


def test_scratch_target_accepted() -> None:
    assert scratch("harrison-probe.localhost").base_url == "http://127.0.0.1:8081"


def test_client_takes_only_scratch_targets() -> None:
    with pytest.raises(TypeError):
        ErpClient("http://127.0.0.1:8080", TokenAuth("k", SecretStr(SECRET)))  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]


# ---------------------------------------------------------------- auth and secrets


def test_token_auth_header_and_no_login() -> None:
    fake = Fake()
    fake.on("GET", TODO, doc(name="T-1"))
    client(fake, TokenAuth("key1", SecretStr(SECRET))).get_doc("ToDo", "T-1")
    assert [r.url.path for r in fake.requests] == [TODO]
    assert fake.requests[0].headers["Authorization"] == f"token key1:{SECRET}"
    assert fake.requests[0].headers["Host"] == "unit.localhost"


def test_password_login_once() -> None:
    fake = Fake()
    fake.on("GET", TODO, doc(name="T-1"))
    c = client(fake)
    c.get_doc("ToDo", "T-1")
    c.get_doc("ToDo", "T-1")
    assert [r.url.path for r in fake.requests].count("/api/method/login") == 1


def test_secrets_never_in_repr_or_errors() -> None:
    def failing_login(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": f"bad password {PASSWORD}"})

    c = ErpClient(
        scratch("unit.localhost"),
        PasswordAuth("Administrator", SecretStr(PASSWORD)),
        transport=httpx.MockTransport(failing_login),
    )
    assert PASSWORD not in repr(c)
    with pytest.raises(PermissionDenied) as e:
        c.get_doc("ToDo", "T-1")
    assert PASSWORD not in str(e.value)
    t = ErpClient(scratch("unit.localhost"), TokenAuth("k", SecretStr(SECRET)), transport=httpx.MockTransport(Fake()))
    assert SECRET not in repr(t) and SECRET not in repr(TokenAuth("k", SecretStr(SECRET)))


# ---------------------------------------------------------------- error mapping


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (err(417, "TimestampMismatchError", "Document has been modified"), Conflict),
        (err(404, "DoesNotExistError"), NotFound),
        (err(403, "PermissionError"), PermissionDenied),
        (err(409, "DuplicateEntryError"), AlreadyExists),
        (err(417, "ValidationError", "Budget exceeded"), ValidationFailed),
        (err(417, "MandatoryError"), ValidationFailed),
        (err(500), ServerError),
        (httpx.Response(200, text="<html>"), UnexpectedResponse),
        (httpx.Response(200, json={"data": []}), UnexpectedResponse),
    ],
)
def test_error_mapping_on_write(response: httpx.Response, error: type[Exception]) -> None:
    fake = Fake()
    fake.on("PUT", TODO, response)
    fake.on("GET", TODO, doc(name="T-1", description="x"))
    with pytest.raises(error):
        client(fake).update("ToDo", "T-1", {"description": "x"}, expected_modified="m1")
    assert len(fake.sent("PUT")) == 1  # never retried


def test_server_message_included() -> None:
    fake = Fake()
    fake.on("PUT", TODO, err(417, "ValidationError", "Annual budget exceeded"))
    with pytest.raises(ValidationFailed, match="Annual budget exceeded") as e:
        client(fake).update("ToDo", "T-1", {"description": "x"}, expected_modified="m1")
    assert e.value.status == 417 and e.value.exc_type == "ValidationError"


def test_write_server_error_says_outcome_unknown() -> None:
    fake = Fake()
    fake.on("PUT", TODO, err(500))
    with pytest.raises(ServerError, match="UNKNOWN"):
        client(fake).update("ToDo", "T-1", {"description": "x"}, expected_modified="m1")


# ---------------------------------------------------------------- retries


def test_read_retried_on_503_then_succeeds() -> None:
    fake = Fake()
    fake.on("GET", TODO, err(503), err(503), doc(name="T-1"))
    assert client(fake).get_doc("ToDo", "T-1")["name"] == "T-1"
    assert len(fake.sent("GET")) == 3


def test_read_retries_are_bounded() -> None:
    fake = Fake()
    fake.on("GET", TODO, err(503))
    with pytest.raises(ServerError):
        client(fake, read_attempts=2).get_doc("ToDo", "T-1")
    assert len(fake.sent("GET")) == 2


def test_read_not_retried_on_404() -> None:
    fake = Fake()
    fake.on("GET", TODO, err(404, "DoesNotExistError"))
    with pytest.raises(NotFound):
        client(fake).get_doc("ToDo", "T-1")
    assert len(fake.sent("GET")) == 1


def test_read_transport_error_retried() -> None:
    fake = Fake()
    calls = {"n": 0}

    def flaky(r: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ConnectError("refused", request=r)
        return doc(name="T-1")

    fake.on("GET", TODO, flaky)
    assert client(fake).get_doc("ToDo", "T-1")["name"] == "T-1"
    assert calls["n"] == 3


def test_write_transport_error_not_retried_and_unknown() -> None:
    fake = Fake()

    def boom(r: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=r)

    fake.on("PUT", TODO, boom)
    with pytest.raises(Transport, match="UNKNOWN"):
        client(fake).update("ToDo", "T-1", {"description": "x"}, expected_modified="m1")
    assert len(fake.sent("PUT")) == 1


# ---------------------------------------------------------------- compare-and-set and read-back


def test_update_sends_modified_and_reads_back() -> None:
    fake = Fake()
    fake.on("PUT", TODO, doc(name="T-1"))
    fake.on("GET", TODO, doc(name="T-1", description="new", modified="m2"))
    stored = client(fake).update("ToDo", "T-1", {"description": "new"}, expected_modified="m1")
    assert json.loads(fake.sent("PUT")[0].content) == {"description": "new", "modified": "m1"}
    assert stored["modified"] == "m2"


@pytest.mark.parametrize("field", ["modified", "name", "docstatus"])
def test_update_refuses_system_fields(field: str) -> None:
    fake = Fake()
    with pytest.raises(WriteRefused):
        client(fake).update("ToDo", "T-1", {field: "x"}, expected_modified="m1")
    assert fake.requests == []


def test_read_back_mismatch_on_silent_noop() -> None:
    """Stage-1 gotcha: 200 on a child-table PUT, nothing written."""
    fake = Fake()
    fake.on("PUT", "/api/resource/Workflow/W", doc(name="W"))
    fake.on("GET", "/api/resource/Workflow/W", doc(name="W", transitions=[]))
    rows = [{"name": "old-row-id", "state": "Draft", "action": "Submit", "next_state": "Pending"}]
    with pytest.raises(ReadBackMismatch) as e:
        client(fake).update("Workflow", "W", {"transitions": rows}, expected_modified="m1")
    assert e.value.fields == ["transitions"]


def test_read_back_ignores_row_ids_and_normalises_values() -> None:
    fake = Fake()
    fake.on("PUT", "/api/resource/Budget/B", doc(name="B"))
    stored_rows = [{"name": "new-id", "idx": 1, "account": "5310", "budget_amount": 18000.0}]
    fake.on("GET", "/api/resource/Budget/B", doc(name="B", applicable_on_purchase_order=1, accounts=stored_rows))
    want = {
        "applicable_on_purchase_order": True,
        "accounts": [{"name": "stale-id", "account": "5310", "budget_amount": "18000.00"}],
    }
    client(fake).update("Budget", "B", want, expected_modified="m1")


def test_insert_reads_back() -> None:
    fake = Fake()
    fake.on("POST", "/api/resource/Cost Center", doc(name="Roads - VOE"))
    fake.on("GET", "/api/resource/Cost Center/Roads - VOE", doc(name="Roads - VOE", cost_center_name="Roads"))
    assert client(fake).insert("Cost Center", {"cost_center_name": "Roads"})["name"] == "Roads - VOE"
    with pytest.raises(ReadBackMismatch):
        client(fake).insert("Cost Center", {"cost_center_name": "Parks"})


def test_submit_checks_docstatus() -> None:
    fake = Fake()
    fake.on("PUT", "/api/resource/Budget/B", doc(name="B"))
    fake.on("GET", "/api/resource/Budget/B", doc(name="B", docstatus=0))
    with pytest.raises(ReadBackMismatch):
        client(fake).submit("Budget", "B", expected_modified="m1")
    assert json.loads(fake.sent("PUT")[0].content) == {"docstatus": 1, "modified": "m1"}


# ---------------------------------------------------------------- refused writes (before any request)


@pytest.mark.parametrize("doctype", ["User Permission", "User", "Custom DocPerm"])
def test_never_written_doctypes(doctype: str) -> None:
    fake = Fake()
    c = client(fake)
    for call in (
        lambda: c.insert(doctype, {"user": "a@b.c"}),
        lambda: c.update(doctype, "X", {"for_value": "Y"}, expected_modified="m"),
        lambda: c.submit(doctype, "X", expected_modified="m"),
        lambda: c.delete(doctype, "X", expected_modified="m"),
        lambda: c.call_write(
            "frappe.model.rename_doc.update_document_title",
            {},
            precondition=Precondition(doctype, "X", "m"),
        ),
    ):
        with pytest.raises(WriteRefused):
            call()
    assert fake.requests == []


@pytest.mark.parametrize("docstatus", [1, 2])
def test_delete_refuses_posted_documents(docstatus: int) -> None:
    fake = Fake()
    fake.on("GET", "/api/resource/Budget/B", doc(name="B", docstatus=docstatus, modified="m1"))
    with pytest.raises(WriteRefused, match="never deletes posted"):
        client(fake).delete("Budget", "B", expected_modified="m1")
    assert fake.sent("DELETE") == []


def test_delete_compare_and_set() -> None:
    fake = Fake()
    fake.on("GET", TODO, doc(name="T-1", docstatus=0, modified="m2"))
    with pytest.raises(Conflict):
        client(fake).delete("ToDo", "T-1", expected_modified="m1")
    assert fake.sent("DELETE") == []


def test_delete_confirms_gone() -> None:
    fake = Fake()
    fake.on("GET", TODO, doc(name="T-1", docstatus=0, modified="m1"), err(404, "DoesNotExistError"))
    fake.on("DELETE", TODO, httpx.Response(202, json={"data": "ok"}))
    client(fake).delete("ToDo", "T-1", expected_modified="m1")
    assert len(fake.sent("DELETE")) == 1


def test_methods_must_be_listed() -> None:
    fake = Fake()
    c = client(fake)
    with pytest.raises(WriteRefused):
        c.call_write("frappe.client.delete", {"doctype": "Budget"}, precondition=None)
    with pytest.raises(WriteRefused):
        c.call_read("frappe.client.set_value")
    with pytest.raises(WriteRefused):  # would drop every custom permission of a doctype
        c.call_write("frappe.core.page.permission_manager.permission_manager.reset", {}, precondition=None)
    assert fake.requests == []


def test_call_write_precondition_conflict_sends_nothing() -> None:
    fake = Fake()
    fake.on("GET", "/api/resource/Cost Center/Roads - VOE", doc(name="Roads - VOE", modified="m2"))
    with pytest.raises(Conflict):
        client(fake).call_write(
            "erpnext.accounts.utils.update_cost_center",
            {"docname": "Roads - VOE"},
            precondition=Precondition("Cost Center", "Roads - VOE", "m1"),
        )
    assert fake.sent("POST") == []


# ---------------------------------------------------------------- lists


def test_get_list_pages_until_short_page() -> None:
    rows = [{"name": f"B-{i}"} for i in range(5)]
    fake = Fake()

    def page(r: httpx.Request) -> httpx.Response:
        start, size = int(r.url.params["limit_start"]), int(r.url.params["limit_page_length"])
        return httpx.Response(200, json={"data": rows[start : start + size]})

    fake.on("GET", "/api/resource/Budget", page)
    got = client(fake).get_list("Budget", page_size=2, filters=[["docstatus", "=", 1]])
    assert got == rows
    assert [r.url.params["limit_start"] for r in fake.sent()] == ["0", "2", "4"]
    assert json.loads(fake.sent()[0].url.params["filters"]) == [["docstatus", "=", 1]]


def test_get_list_max_rows() -> None:
    fake = Fake()
    fake.on("GET", "/api/resource/Budget", httpx.Response(200, json={"data": [{"name": "x"}] * 3}))
    with pytest.raises(UnexpectedResponse, match="more than 5 rows"):
        client(fake).get_list("Budget", page_size=3, max_rows=5)
