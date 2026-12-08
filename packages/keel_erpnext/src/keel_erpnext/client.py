"""ERPNext REST client for Keel (brief §6 config engine; stage-1 rows 3, 14, 17 and the child-table gotcha).

Rules this client enforces in code:
- Only a `ScratchTarget` can be built (target.py), so Phase 2 cannot reach live.
- Every update, submit and delete is compare-and-set: the caller passes the `modified` it read. For REST updates
  Frappe itself rejects a stale value (HTTP 417 TimestampMismatchError, stage-1 P03); for deletes and method calls
  Keel compares first (a narrow race remains between the check and the call, noted in the method docstrings).
- Every insert, update and submit is read back. If the stored document does not show the requested values, the
  call raises ReadBackMismatch even though ERPNext answered 200.
- Reads are retried a bounded number of times on transport errors and 502/503/504. Writes are never retried: a
  write that fails without a clear answer raises Transport or ServerError and its outcome is UNKNOWN until the
  caller reads the document back.
- Writes to doctypes Keel never manages (User Permission per ADR 0008, User) and deletes of submitted or cancelled
  documents are refused before any request.
- Only whitelisted methods named in READ_METHODS / WRITE_METHODS can be called.
- List reads page explicitly: Frappe's REST list defaults to 20 rows (frappe/api/v1.py, Frappe 16.55.1).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import TracebackType
from typing import Any, Self, cast
from urllib.parse import quote

import httpx
from pydantic import SecretStr

from keel_erpnext.errors import (
    AlreadyExists,
    Conflict,
    ErpError,
    NotFound,
    PermissionDenied,
    ReadBackMismatch,
    ServerError,
    Transport,
    UnexpectedResponse,
    ValidationFailed,
    WriteRefused,
)
from keel_erpnext.target import ScratchTarget

Doc = dict[str, Any]

NEVER_WRITTEN = frozenset({"User Permission", "User", "Custom DocPerm"})
"""ADR 0008 (User Permissions are read and reported only), brief §6 (Keel does not manage people's accounts), and
Custom DocPerm: one raw row replaces every standard row of its doctype (Frappe `model/meta.py:637-650`), so
permissions change only through the permission manager methods below (`keel_erpnext.writes`)."""

READ_METHODS = frozenset(
    {
        "frappe.utils.change_log.get_versions",
        "frappe.client.get_count",
        "frappe.desk.form.load.getdoctype",
    }
)
WRITE_METHODS = frozenset(
    {
        "frappe.desk.page.setup_wizard.setup_wizard.setup_complete",  # stage-1 row 8
        "frappe.model.rename_doc.update_document_title",  # stage-1 row 11
        "erpnext.accounts.utils.update_cost_center",  # stage-1 row 11 (cost centre rename)
        "erpnext.accounts.doctype.budget.budget.revise_budget",  # stage-1 row 10 / D-14
        # Permission manager (System Manager only; copy the standard rows before changing one). A narrowing is an
        # update to 0; `remove` is used only by undo, for a row Keel itself added (a Role cannot be deleted while a
        # permission row names it: LinkExistsError, scratch probe 2026-12-07). Never `reset`.
        "frappe.core.page.permission_manager.permission_manager.add",
        "frappe.core.page.permission_manager.permission_manager.update",
        "frappe.core.page.permission_manager.permission_manager.remove",
    }
)
_SYSTEM_FIELDS = frozenset({"name", "modified", "docstatus", "doctype", "owner", "creation", "modified_by", "idx"})
_RETRY_STATUS = frozenset({502, 503, 504})


@dataclass(frozen=True)
class PasswordAuth:
    user: str
    password: SecretStr


@dataclass(frozen=True)
class TokenAuth:
    api_key: str
    api_secret: SecretStr


@dataclass(frozen=True)
class Precondition:
    """The document a method call changes, and the `modified` Keel last read for it."""

    doctype: str
    name: str
    modified: str


class ErpClient:
    def __init__(
        self,
        target: ScratchTarget,
        auth: PasswordAuth | TokenAuth,
        *,
        timeout: httpx.Timeout | None = None,
        read_attempts: int = 3,
        backoff_s: float = 0.5,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not isinstance(target, ScratchTarget):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError("Phase 2 clients take a ScratchTarget only")
        if not 1 <= read_attempts <= 5:
            raise ValueError("read_attempts must be between 1 and 5")
        self.target = target
        self._auth = auth
        self._read_attempts = read_attempts
        self._backoff_s = backoff_s
        self._sleep = sleep
        headers = {"Host": target.site, "Accept": "application/json"}
        if isinstance(auth, TokenAuth):
            headers["Authorization"] = f"token {auth.api_key}:{auth.api_secret.get_secret_value()}"
        self._http = httpx.Client(
            base_url=target.base_url,
            headers=headers,
            timeout=timeout or httpx.Timeout(30.0, connect=5.0),
            transport=transport,
            follow_redirects=False,
        )
        self._logged_in = isinstance(auth, TokenAuth)

    def __repr__(self) -> str:
        return f"ErpClient(site={self.target.site!r}, auth={type(self._auth).__name__})"

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object | type[BaseException] | TracebackType | None) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------ reads

    def versions(self) -> dict[str, str]:
        message = self.call_read("frappe.utils.change_log.get_versions")
        if not isinstance(message, dict):
            raise UnexpectedResponse("get_versions did not return a mapping")
        apps = cast(dict[str, Any], message)
        return {str(app): str(cast(dict[str, Any], info)["version"]) for app, info in apps.items()}

    def get_doc(self, doctype: str, name: str) -> Doc:
        resp = self._send("GET", _doc_path(doctype, name), read=True, context=f"{doctype} {name!r}")
        return _data_dict(resp, f"{doctype} {name!r}")

    def get_list(
        self,
        doctype: str,
        *,
        fields: Sequence[str] = ("name",),
        filters: Sequence[Sequence[Any]] | Mapping[str, Any] | None = None,
        order_by: str = "name asc",
        page_size: int = 500,
        max_rows: int = 100_000,
    ) -> list[Doc]:
        """All matching rows, fetched page by page with a stable order. Raises if more than `max_rows` match."""
        if not 1 <= page_size <= 1000:
            raise ValueError("page_size must be between 1 and 1000")
        rows: list[Doc] = []
        start = 0
        while True:
            params: dict[str, str | int] = {
                "fields": json.dumps(list(fields)),
                "order_by": order_by,
                "limit_start": start,
                "limit_page_length": page_size,
            }
            if filters is not None:
                params["filters"] = json.dumps(filters)
            resp = self._send(
                "GET", f"/api/resource/{quote(doctype, safe='')}", params=params, read=True, context=doctype
            )
            page = _json(resp, doctype).get("data")
            if not isinstance(page, list):
                raise UnexpectedResponse(f"{doctype} list: `data` is not a list", status=resp.status_code)
            rows.extend(page)  # pyright: ignore[reportUnknownArgumentType]
            if len(rows) > max_rows:
                raise UnexpectedResponse(f"{doctype} list: more than {max_rows} rows")
            if len(page) < page_size:  # pyright: ignore[reportUnknownArgumentType]
                return rows
            start += page_size

    def call_read(self, method: str, **params: str | int) -> Any:
        if method not in READ_METHODS:
            raise WriteRefused(f"{method} is not in READ_METHODS")
        resp = self._send("GET", f"/api/method/{method}", params=dict(params), read=True, context=method)
        return _json(resp, method).get("message")

    # ------------------------------------------------------------ writes (never retried)

    def insert(self, doctype: str, doc: Mapping[str, Any]) -> Doc:
        """Create a document and return it as read back."""
        _refuse_doctype(doctype)
        resp = self._send("POST", f"/api/resource/{quote(doctype, safe='')}", json=dict(doc), context=doctype)
        created = _data_dict(resp, doctype)
        stored = self.get_doc(doctype, str(created["name"]))
        _check_read_back(doctype, str(created["name"]), doc, stored)
        return stored

    def update(self, doctype: str, name: str, changes: Mapping[str, Any], *, expected_modified: str) -> Doc:
        """Change fields on a document if it still has `expected_modified`; return it as read back.

        Frappe compares `modified` inside the save (HTTP 417 TimestampMismatchError → Conflict). Child tables are
        replaced as a whole, so pass the complete desired rows.
        """
        _refuse_doctype(doctype)
        if bad := sorted(set(changes) & _SYSTEM_FIELDS):
            raise WriteRefused(f"{doctype} {name!r}: update may not set {', '.join(bad)}")
        body = {**changes, "modified": expected_modified}
        _data_dict(self._send("PUT", _doc_path(doctype, name), json=body, context=f"{doctype} {name!r}"), doctype)
        stored = self.get_doc(doctype, name)
        _check_read_back(doctype, name, changes, stored)
        return stored

    def submit(self, doctype: str, name: str, *, expected_modified: str) -> Doc:
        """Submit a draft (docstatus 0 → 1) with compare-and-set; return it as read back."""
        _refuse_doctype(doctype)
        resp = self._send(
            "PUT",
            _doc_path(doctype, name),
            json={"docstatus": 1, "modified": expected_modified},
            context=f"{doctype} {name!r}",
        )
        _data_dict(resp, doctype)
        stored = self.get_doc(doctype, name)
        if stored.get("docstatus") != 1:
            raise ReadBackMismatch(
                f"{doctype} {name!r}: submit returned success but docstatus is not 1", fields=["docstatus"]
            )
        return stored

    def delete(self, doctype: str, name: str, *, expected_modified: str) -> None:
        """Delete a draft config document. Submitted or cancelled documents are never deleted.

        Frappe's DELETE has no compare-and-set, so Keel reads `modified` first. A change made between that read
        and the DELETE is not detected (a race window of one round trip).
        """
        _refuse_doctype(doctype)
        current = self.get_doc(doctype, name)
        if current.get("docstatus", 0) != 0:
            raise WriteRefused(f"{doctype} {name!r} is submitted or cancelled; Keel never deletes posted documents")
        if current.get("modified") != expected_modified:
            raise Conflict(f"{doctype} {name!r} changed since it was read (modified differs)")
        self._send("DELETE", _doc_path(doctype, name), context=f"{doctype} {name!r}")
        try:
            self.get_doc(doctype, name)
        except NotFound:
            return
        raise ReadBackMismatch(f"{doctype} {name!r}: delete returned success but the document still exists", fields=[])

    def call_write(self, method: str, args: Mapping[str, Any], *, precondition: Precondition | None) -> Any:
        """Call a whitelisted write method. Never retried.

        With a precondition, Keel first checks that the document still has the `modified` it read (same race
        window as delete). The caller reads back whatever the method changed. `precondition=None` must be passed
        explicitly, for calls that create rather than change (setup_complete).
        """
        if method not in WRITE_METHODS:
            raise WriteRefused(f"{method} is not in WRITE_METHODS")
        if precondition is not None:
            _refuse_doctype(precondition.doctype)
            current = self.get_doc(precondition.doctype, precondition.name)
            if current.get("modified") != precondition.modified:
                raise Conflict(f"{precondition.doctype} {precondition.name!r} changed since it was read")
        resp = self._send("POST", f"/api/method/{method}", json=dict(args), context=method)
        return _json(resp, method).get("message")

    # ------------------------------------------------------------ transport

    def _login(self) -> None:
        assert isinstance(self._auth, PasswordAuth)
        try:
            resp = self._http.post(
                "/api/method/login",
                data={"usr": self._auth.user, "pwd": self._auth.password.get_secret_value()},
            )
        except httpx.HTTPError as e:
            raise Transport(f"login to {self.target.site}: {type(e).__name__}") from None
        if resp.status_code != 200:
            # Body not echoed: Frappe may repeat input; the password must never reach an error message.
            raise PermissionDenied(f"login to {self.target.site} failed", status=resp.status_code)
        self._logged_in = True

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        json: Mapping[str, Any] | None = None,
        read: bool = False,
        context: str,
    ) -> httpx.Response:
        if not self._logged_in:
            self._login()
        attempts = self._read_attempts if read else 1
        for attempt in range(1, attempts + 1):
            try:
                resp = self._http.request(method, path, params=params, json=json)
            except httpx.HTTPError as e:
                if attempt < attempts:
                    self._sleep(self._backoff_s * attempt)
                    continue
                outcome = "" if read else " (write outcome UNKNOWN; read back before retrying)"
                raise Transport(f"{method} {context}: {type(e).__name__}{outcome}") from None
            if read and resp.status_code in _RETRY_STATUS and attempt < attempts:
                self._sleep(self._backoff_s * attempt)
                continue
            if resp.is_success:
                return resp
            raise _error_for(resp, method, context, read=read)
        raise AssertionError("unreachable")  # pragma: no cover


# ---------------------------------------------------------------- helpers


def _doc_path(doctype: str, name: str) -> str:
    return f"/api/resource/{quote(doctype, safe='')}/{quote(name, safe='')}"


def _refuse_doctype(doctype: str) -> None:
    if doctype in NEVER_WRITTEN:
        raise WriteRefused(f"Keel never writes {doctype} records")


def _json(resp: httpx.Response, context: str) -> dict[str, Any]:
    try:
        body = resp.json()
    except ValueError:
        raise UnexpectedResponse(f"{context}: response is not JSON", status=resp.status_code) from None
    if not isinstance(body, dict):
        raise UnexpectedResponse(f"{context}: response is not a JSON object", status=resp.status_code)
    return body  # pyright: ignore[reportUnknownVariableType]


def _data_dict(resp: httpx.Response, context: str) -> Doc:
    data = _json(resp, context).get("data")
    if not isinstance(data, dict):
        raise UnexpectedResponse(f"{context}: `data` is not an object", status=resp.status_code)
    return data  # pyright: ignore[reportUnknownVariableType]


def server_messages(resp: httpx.Response) -> list[str]:
    """Frappe's user-facing messages: `_server_messages` is a JSON list of JSON objects with a `message` key."""
    try:
        raw = cast(dict[str, Any], resp.json()).get("_server_messages")
        items = cast(list[Any], json.loads(raw)) if isinstance(raw, str) else []
        out: list[str] = []
        for item in items:
            msg = cast(dict[str, Any], json.loads(item)).get("message") if isinstance(item, str) else None
            if isinstance(msg, str):
                out.append(msg)
        return out
    except (ValueError, AttributeError):
        return []


def _error_for(resp: httpx.Response, method: str, context: str, *, read: bool) -> ErpError:
    status = resp.status_code
    try:
        body: object = resp.json()
        exc_type = cast(dict[str, Any], body).get("exc_type") if isinstance(body, dict) else None
    except ValueError:
        exc_type = None
    exc_type = exc_type if isinstance(exc_type, str) else None
    detail = "; ".join(server_messages(resp))[:500]
    msg = (
        f"{method} {context}: HTTP {status}" + (f" {exc_type}" if exc_type else "") + (f": {detail}" if detail else "")
    )
    kw: dict[str, Any] = {"status": status, "exc_type": exc_type}
    if exc_type == "TimestampMismatchError":
        return Conflict(msg, **kw)
    if status == 404 or exc_type == "DoesNotExistError":
        return NotFound(msg, **kw)
    if status in (401, 403) or exc_type == "PermissionError":
        return PermissionDenied(msg, **kw)
    if status == 409 or exc_type == "DuplicateEntryError":
        return AlreadyExists(msg, **kw)
    if status == 417 or (400 <= status < 500):
        return ValidationFailed(msg, **kw)
    if status >= 500:
        return ServerError(msg + ("" if read else " (write outcome UNKNOWN; read back before retrying)"), **kw)
    return UnexpectedResponse(msg, **kw)


def _same(desired: Any, stored: Any) -> bool:
    if isinstance(desired, bool):  # Frappe stores Check fields as 0/1
        return isinstance(stored, bool | int) and int(stored) == int(desired)
    numeric = (int, float, Decimal)
    if isinstance(desired, numeric) or (isinstance(desired, str) and isinstance(stored, numeric)):
        try:
            return Decimal(str(desired)) == Decimal(str(stored))
        except InvalidOperation:
            return False
    if isinstance(desired, Sequence) and not isinstance(desired, str):
        want = cast(Sequence[Any], desired)
        if not isinstance(stored, list):
            return False
        have = cast(list[Any], stored)
        return len(want) == len(have) and all(_same(d, s) for d, s in zip(want, have, strict=True))
    if isinstance(desired, Mapping):
        if not isinstance(stored, dict):
            return False
        want_map = cast(Mapping[str, Any], desired)
        have_map = cast(dict[str, Any], stored)
        return all(k == "name" or _same(v, have_map.get(k)) for k, v in want_map.items())
    if desired is None:
        return stored in (None, "")
    return desired == stored


def mismatched_fields(desired: Mapping[str, Any], stored: Mapping[str, Any]) -> Iterator[str]:
    """Field names whose stored value does not match the desired one. Child rows compare only the keys given;
    row `name` ids are ignored, because Frappe may assign new ones."""
    for key, value in desired.items():
        if key in _SYSTEM_FIELDS:
            continue
        if not _same(value, stored.get(key)):
            yield key


def _check_read_back(doctype: str, name: str, desired: Mapping[str, Any], stored: Doc) -> None:
    if bad := sorted(mismatched_fields(desired, stored)):
        raise ReadBackMismatch(
            f"{doctype} {name!r}: ERPNext reported success but these fields do not hold the requested values: "
            + ", ".join(bad),
            fields=bad,
        )
