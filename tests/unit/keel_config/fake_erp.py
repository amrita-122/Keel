"""A small stateful fake of ERPNext's REST API for apply tests (httpx.MockTransport). Not a model of ERPNext
behaviour beyond what stage 1 proved: names are assigned on insert, `modified` changes on every write, and a PUT with
a stale `modified` gets HTTP 417 TimestampMismatchError with nothing written (rows 3, 17)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote

import httpx
from pydantic import SecretStr

from keel_erpnext import ErpClient, PasswordAuth, scratch

SITE = "unit.localhost"


class FakeErp:
    def __init__(self) -> None:
        self.docs: dict[str, dict[str, dict[str, Any]]] = {}
        self.writes: list[tuple[str, str, str]] = []
        self.counter = 0
        self.fail_next: dict[str, Callable[[], None]] = {}
        """method → hook run on the next request of that method (raise to simulate a transport error)."""
        self.lose_response: set[str] = set()
        """methods whose next write is applied but whose response is lost (raises after the write)."""

    def tick(self) -> str:
        self.counter += 1
        return f"2026-12-07 10:00:00.{self.counter:06d}"

    def add(self, doctype: str, name: str, **fields: Any) -> dict[str, Any]:
        doc = {"name": name, "doctype": doctype, "docstatus": 0, "modified": self.tick(), **fields}
        self.docs.setdefault(doctype, {})[name] = doc
        return doc

    def edit(self, doctype: str, name: str, **fields: Any) -> None:
        """Another session changes a record (bumps modified)."""
        self.docs[doctype][name].update(fields, modified=self.tick())

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path = unquote(req.url.path)
        if path == "/api/method/login":
            return httpx.Response(200, json={"message": "Logged In"})
        if hook := self.fail_next.pop(req.method, None):
            hook()
        parts = path.removeprefix("/api/resource/").split("/", 1)
        doctype = parts[0]
        name = parts[1] if len(parts) > 1 else None
        table = self.docs.setdefault(doctype, {})
        if req.method == "GET" and name is None:
            filters = json.loads(req.url.params.get("filters", "[]"))
            rows = [d for d in table.values() if all(_match(d.get(k), op, v) for k, op, v in filters)]
            start = int(req.url.params.get("limit_start", 0))
            size = int(req.url.params.get("limit_page_length", 20))
            return httpx.Response(200, json={"data": [{"name": d["name"]} for d in rows][start : start + size]})
        if req.method == "GET":
            if name not in table:
                return httpx.Response(404, json={"exc_type": "DoesNotExistError"})
            return httpx.Response(200, json={"data": table[name]})
        body = json.loads(req.content or b"{}")
        if req.method == "POST":
            new_name = body.get("name") or f"{doctype.upper().replace(' ', '-')}-{len(table) + 1:05d}"
            if new_name in table:
                return httpx.Response(409, json={"exc_type": "DuplicateEntryError"})
            doc = {"docstatus": 0, **body, "name": new_name, "doctype": doctype, "modified": self.tick()}
            table[new_name] = doc
            self.writes.append(("POST", doctype, new_name))
            return self._maybe_lose("POST", {"data": doc})
        if req.method == "PUT":
            assert name is not None
            doc = table.get(name)
            if doc is None:
                return httpx.Response(404, json={"exc_type": "DoesNotExistError"})
            if body.get("modified") != doc["modified"]:
                return httpx.Response(417, json={"exc_type": "TimestampMismatchError"})
            doc.update({k: v for k, v in body.items() if k != "modified"}, modified=self.tick())
            self.writes.append(("PUT", doctype, name))
            return self._maybe_lose("PUT", {"data": doc})
        if req.method == "DELETE":
            assert name is not None
            table.pop(name, None)
            self.writes.append(("DELETE", doctype, name))
            return httpx.Response(202, json={"message": "ok"})
        return httpx.Response(405)

    def _maybe_lose(self, method: str, payload: dict[str, Any]) -> httpx.Response:
        if method in self.lose_response:
            self.lose_response.discard(method)
            raise httpx.ReadTimeout("response lost after the write")
        return httpx.Response(200, json=payload)

    def client(self) -> ErpClient:
        return ErpClient(
            scratch(SITE),
            PasswordAuth("Administrator", SecretStr("unit-password")),
            transport=httpx.MockTransport(self),
            sleep=lambda _s: None,
        )


def _match(stored: Any, op: str, wanted: Any) -> bool:
    if op == "in":
        return stored in wanted
    if isinstance(wanted, bool | int) and isinstance(stored, bool | int):
        return int(stored) == int(wanted)
    return stored == wanted
