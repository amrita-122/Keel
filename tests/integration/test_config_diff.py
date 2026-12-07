"""keel_config read-only diff against the real scratch site. Proves the diff sends reads only."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from conftest import SITE, _scratch_password  # pyright: ignore[reportPrivateUsage]
from pydantic import JsonValue

from keel_config.plan import Action, ErpReader, compute_plan, resolve_implementation
from keel_erpnext import ErpClient, PasswordAuth, scratch
from keel_erpnext.mapping import map_requirements
from keel_spec import load_spec, requirements_hash

pytestmark = pytest.mark.integration
EXAMPLE = Path(__file__).resolve().parents[2] / "packages" / "keel_spec" / "examples" / "example-village.yaml"


class Recording(httpx.HTTPTransport):
    def __init__(self) -> None:
        super().__init__()
        self.methods: list[tuple[str, str]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.methods.append((request.method, request.url.path))
        return super().handle_request(request)


def test_diff_on_scratch_is_read_only_and_blocked_for_the_example() -> None:
    spec = load_spec(EXAMPLE)
    mapping = map_requirements(spec.requirements)
    rec = Recording()
    with ErpClient(scratch(SITE), PasswordAuth("Administrator", _scratch_password()), transport=rec) as c:
        plan = compute_plan(
            resolve_implementation(spec, mapping.objects),
            ErpReader(c),
            site=SITE,
            requirements_hash=requirements_hash(spec),
            unsupported=mapping.unsupported,
        )
    assert plan.blocked and {u.requirement_id for u in plan.unsupported} >= {"budget-library-books-2026"}
    assert plan.items[0].keel_id == "erp-company" and plan.items[0].action is Action.CREATE  # no company here
    non_reads = [(m, p) for m, p in rec.methods if m != "GET" and p != "/api/method/login"]
    assert non_reads == [], non_reads


def test_effective_permissions_read_from_standard_rows_when_not_customised(erp: ErpClient) -> None:
    from keel_erpnext.reader import ErpReader as Reader

    reader = Reader(erp)
    if reader.count("Custom DocPerm", {"parent": "Purchase Order"}):
        pytest.skip("Purchase Order is customised on this site; the fallback does not apply")
    key: dict[str, JsonValue] = {"parent": "Purchase Order", "role": "Purchase User", "permlevel": 0, "if_owner": 0}
    (name,) = reader.find("Custom DocPerm", key)
    row = reader.get("Custom DocPerm", name)
    assert name.startswith("standard:")
    # ERPNext 16.53.0 standard DocPerm for Purchase User on Purchase Order (scratch metadata, 2026-12-07)
    assert [row[f] for f in ("read", "write", "create", "submit", "cancel")] == [1, 1, 1, 1, 1]
