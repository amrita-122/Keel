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
        self.wizard_noop = False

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
        if path.startswith("/api/method/"):
            return self._method(path.removeprefix("/api/method/"), json.loads(req.content or b"{}"))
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

    # Frappe 16.55.1 behaviour as read in the source (keel_erpnext/writes.py docstring), nothing more.
    def _method(self, method: str, args: dict[str, Any]) -> httpx.Response:
        perms = self.docs.setdefault("Custom DocPerm", {})
        short = method.rsplit(".", 1)[-1]
        if short == "remove":
            for name in [n for n, r in perms.items() if r["parent"] == args["doctype"] and r["role"] == args["role"]
                         and int(r["permlevel"]) == int(args["permlevel"])
                         and int(r.get("if_owner", 0)) == int(args["if_owner"])]:  # fmt: skip
                del perms[name]
            self.writes.append(("METHOD", short, args["doctype"]))
            return httpx.Response(200, json={"message": None})
        if short in ("add", "update"):
            parent = args["parent"] if short == "add" else args["doctype"]
            if not any(r["parent"] == parent for r in perms.values()):  # setup_custom_perms → copy_perms
                for std in self.docs.get("DocType", {}).get(parent, {}).get("permissions", []):
                    self._perm_row({**std, "parent": parent})
            mine = [r for r in perms.values() if r["parent"] == parent and r["role"] == args["role"]
                    and int(r["permlevel"]) == int(args["permlevel"])]  # fmt: skip
            if short == "add":
                if not any(int(r.get("if_owner", 0)) == 0 for r in mine):
                    self._perm_row({"parent": parent, "role": args["role"], "permlevel": args["permlevel"],
                                    "if_owner": 0, "read": 1})  # fmt: skip
            elif mine:  # update_permission_property: looked up WITHOUT if_owner, first row wins
                mine[0].update({args["ptype"]: args["value"]}, modified=self.tick())
            self.writes.append(("METHOD", short, parent))
            return httpx.Response(200, json={"message": None})
        if short == "revise_budget":
            budgets = self.docs["Budget"]
            old = budgets[args["budget_name"]]
            if old["docstatus"] == 1:
                old.update(docstatus=2, modified=self.tick())
            new_name = f"{old['name']}-{sum(1 for b in budgets.values() if b.get('revision_of') == old['name']) + 1}"
            budgets[new_name] = {**old, "name": new_name, "docstatus": 0, "revision_of": old["name"],
                                 "modified": self.tick()}  # fmt: skip
            self.writes.append(("METHOD", short, new_name))
            return self._maybe_lose("METHOD", {"message": new_name})
        if short == "setup_complete":
            return self._setup(json.loads(args["args"]))
        return httpx.Response(403, json={"exc_type": "PermissionError"})

    def empty_site(self) -> None:
        """A new site before the setup wizard: System Settings with setup_complete 0, no Company."""
        self.add("System Settings", "System Settings", setup_complete=0, time_zone=None)

    def _setup(self, a: dict[str, Any]) -> httpx.Response:
        """setup_complete as read in Frappe 16.55.1 / ERPNext 16.53.0: "ok" and nothing done when already complete
        (or when `wizard_noop` simulates another call holding the lock); else System Settings, the Fiscal Year and the
        Company (chart and cost centres are not modelled)."""
        settings = self.docs["System Settings"]["System Settings"]
        if settings["setup_complete"] or self.wizard_noop:
            return httpx.Response(200, json={"message": {"status": "ok"}})
        settings.update(setup_complete=1, time_zone=a["timezone"], modified=self.tick())
        start, end = a["fy_start_date"], a["fy_end_date"]
        self.add("Fiscal Year", start[:4], year=start[:4], year_start_date=start, year_end_date=end)
        company = {"company_name": a["company_name"], "abbr": a["company_abbr"], "default_currency": a["currency"],
                   "country": a["country"], "chart_of_accounts": a["chart_of_accounts"]}  # fmt: skip
        self.add("Company", a["company_name"], **company)
        self.writes.append(("METHOD", "setup_complete", a["company_name"]))
        return self._maybe_lose("METHOD", {"message": {"status": "ok"}})

    def _perm_row(self, fields: dict[str, Any]) -> None:
        perms = self.docs["Custom DocPerm"]
        name = f"perm-{len(perms) + 1}"
        flags = {f: 0 for f in ("read", "write", "create", "submit", "cancel")}
        given = {k: v for k, v in fields.items() if k != "name"}
        perms[name] = {"permlevel": 0, "if_owner": 0, **flags, **given, "name": name, "modified": self.tick()}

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
    if op == "!=":
        return not _match(stored, "=", wanted)
    if isinstance(wanted, bool | int) and isinstance(stored, bool | int):
        return int(stored) == int(wanted)
    return stored == wanted
