"""Read-only view of one site for the plan (keel_config.SiteReader). Uses ErpClient reads only.

Permissions: Frappe uses a doctype's `Custom DocPerm` rows **instead of** its standard `DocPerm` rows as soon as one
custom row exists (Frappe 16.55.1 `model/meta.py:637-650`, read 2026-12-07). So the permissions in effect are the
custom rows if there are any, else the standard rows. `find("Custom DocPerm", ...)` follows that rule: when the
doctype has no custom rows, it matches the standard rows and returns them as `standard:<row name>`. Apply (step 2.5)
must turn those into custom rows through Frappe's permission manager, which copies every standard row first
(`permissions.py:695 setup_custom_perms`); a plain insert of one Custom DocPerm would remove every other role's
access to the doctype.

A doctype that does not exist yet (Fund on an empty site, created by the same plan) has no records: `find` returns no
match after confirming the DocType itself is missing. Any other NotFound is raised.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from pydantic import JsonValue

from keel_erpnext.client import ErpClient
from keel_erpnext.errors import NotFound

CUSTOM_DOCPERM = "Custom DocPerm"
STANDARD_PREFIX = "standard:"


class ErpReader:
    def __init__(self, client: ErpClient) -> None:
        self._client = client
        self._standard: dict[str, dict[str, Any]] = {}

    def find(self, doctype: str, natural_key: Mapping[str, JsonValue]) -> list[str]:
        names = self._find(doctype, natural_key)
        if names or doctype != CUSTOM_DOCPERM:
            return names
        parent = natural_key.get("parent")
        if not isinstance(parent, str):
            raise ValueError("a Custom DocPerm natural key needs its parent doctype")
        if self._find(CUSTOM_DOCPERM, {"parent": parent}):
            return []  # the doctype is customised: the custom rows are the whole truth
        rows = cast(list[dict[str, Any]], self._client.get_doc("DocType", parent).get("permissions") or [])
        out: list[str] = []
        for row in rows:
            if all(_eq(row.get(k), v) for k, v in natural_key.items() if k != "parent"):
                name = STANDARD_PREFIX + str(row["name"])
                self._standard[name] = {**row, "parent": parent}
                out.append(name)
        return out

    def get(self, doctype: str, name: str) -> Mapping[str, Any]:
        if doctype == CUSTOM_DOCPERM and name.startswith(STANDARD_PREFIX):
            return self._standard[name]
        return self._client.get_doc(doctype, name)

    def count(self, doctype: str, filters: Mapping[str, JsonValue]) -> int:
        return len(self._find(doctype, filters))

    def _find(self, doctype: str, natural_key: Mapping[str, JsonValue]) -> list[str]:
        filters = [_filter(key, value) for key, value in sorted(natural_key.items())]
        try:
            rows = self._client.get_list(doctype, fields=("name",), filters=filters)
        except NotFound:
            if self._doctype_exists(doctype):
                raise
            return []  # a doctype the plan creates first (Fund on an empty site) has no records yet
        return [str(r["name"]) for r in rows]

    def _doctype_exists(self, doctype: str) -> bool:
        try:
            self._client.get_doc("DocType", doctype)
        except NotFound:
            return False
        return True


def _filter(key: str, value: JsonValue) -> list[Any]:
    if isinstance(value, list):
        return [key, "in", value]
    return [key, "=", value]


def _eq(stored: Any, wanted: JsonValue) -> bool:
    if isinstance(wanted, bool | int) and isinstance(stored, bool | int):
        return int(stored) == int(wanted)
    return stored == wanted
