"""keel_config read-only diff against the real scratch site. Proves the diff sends reads only."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from conftest import SITE, _scratch_password  # pyright: ignore[reportPrivateUsage]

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
