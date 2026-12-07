"""keel_config plan and read-only diff against an in-memory site. No network, no ERPNext."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue

from keel_config.plan import (
    Action,
    AmbiguousMatch,
    ImplementationMismatch,
    InvalidObjects,
    compute_plan,
    render,
    resolve_implementation,
)
from keel_spec import load_spec
from keel_spec.models import Implementation, ImplementationObject

EXAMPLE = Path(__file__).resolve().parents[3] / "packages" / "keel_spec" / "examples" / "example-village.yaml"
RH = "sha256:" + "0" * 64


class MemorySite:
    """A read-only fake site. Counts reads, and fails the test on any attribute that could write."""

    def __init__(self, records: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.records = records or {}
        self.reads = 0

    def find(self, doctype: str, natural_key: Mapping[str, JsonValue]) -> list[str]:
        self.reads += 1
        rows = self.records.get(doctype, [])
        return [r["name"] for r in rows if all(r.get(k) == v for k, v in natural_key.items())]

    def get(self, doctype: str, name: str) -> Mapping[str, Any]:
        self.reads += 1
        return next(r for r in self.records[doctype] if r["name"] == name)

    def count(self, doctype: str, filters: Mapping[str, JsonValue]) -> int:
        self.reads += 1
        return len(self.find(doctype, filters))


def obj(keel_id: str, doctype: str, key: dict[str, JsonValue], fields: dict[str, JsonValue]) -> ImplementationObject:
    return ImplementationObject(
        keel_id=keel_id, doctype=doctype, natural_key=key, fields=fields, realises=frozenset({"req-x"})
    )


CC = obj("cc-roads", "Cost Center", {"cost_center_name": "Roads", "company": "V"}, {"is_group": False})
BUDGET = obj(
    "budget-roads",
    "Budget",
    {"cost_center": "Roads - V", "account": "5420 - Salt - V", "docstatus": 1},
    {"budget_amount": "64000.00", "applicable_on_purchase_order": True},
)


def test_empty_site_plans_creates_with_all_fields_in_order() -> None:
    plan = compute_plan([CC, BUDGET], MemorySite(), site="s.localhost", requirements_hash=RH)
    assert [(i.step, i.keel_id, i.action) for i in plan.items] == [
        (1, "cc-roads", Action.CREATE),
        (2, "budget-roads", Action.CREATE),
    ]
    assert plan.items[1].desired == {
        "cost_center": "Roads - V",
        "account": "5420 - Salt - V",
        "docstatus": 1,
        "budget_amount": "64000.00",
        "applicable_on_purchase_order": True,
    }
    assert plan.items[0].name is None and plan.items[0].expected_modified is None


def test_matching_site_is_all_none() -> None:
    site = MemorySite(
        {
            "Cost Center": [{"name": "Roads - V", "cost_center_name": "Roads", "company": "V", "is_group": 0,
                             "modified": "m1"}],
            "Budget": [{"name": "BUDGET-00007", "cost_center": "Roads - V", "account": "5420 - Salt - V",
                        "docstatus": 1, "budget_amount": 64000.0, "applicable_on_purchase_order": 1,
                        "modified": "m2"}],
        }
    )  # fmt: skip
    plan = compute_plan([CC, BUDGET], site, site="s.localhost", requirements_hash=RH)
    assert plan.counts() == {"create": 0, "update": 0, "none": 2, "delete": 0}
    assert plan.changes == ()
    assert plan.items[1].name == "BUDGET-00007"  # id map: found by natural key, not by name


def test_update_lists_only_changed_fields_with_before_and_modified() -> None:
    site = MemorySite(
        {"Budget": [{"name": "BUDGET-00009", "cost_center": "Roads - V", "account": "5420 - Salt - V",
                     "docstatus": 1, "budget_amount": 60000.0, "applicable_on_purchase_order": 1,
                     "modified": "2026-12-01 10:00:00.000001"}]}
    )  # fmt: skip
    (item,) = compute_plan([BUDGET], site, site="s.localhost", requirements_hash=RH).items
    assert item.action is Action.UPDATE
    assert item.desired == {"budget_amount": "64000.00"}
    assert item.before == {"budget_amount": 60000.0}
    assert item.expected_modified == "2026-12-01 10:00:00.000001"
    assert item.name == "BUDGET-00009"


def test_ambiguous_natural_key_refuses_to_plan() -> None:
    row = {"cost_center_name": "Roads", "company": "V", "is_group": 0, "modified": "m"}
    site = MemorySite({"Cost Center": [{"name": "Roads - V", **row}, {"name": "Roads - V-1", **row}]})
    with pytest.raises(AmbiguousMatch) as e:
        compute_plan([CC], site, site="s.localhost", requirements_hash=RH)
    assert e.value.keel_id == "cc-roads" and set(e.value.names) == {"Roads - V", "Roads - V-1"}


def test_duplicate_keel_ids_refused_before_any_read() -> None:
    site = MemorySite()
    with pytest.raises(InvalidObjects):
        compute_plan([CC, CC], site, site="s.localhost", requirements_hash=RH)
    assert site.reads == 0


def test_diff_never_plans_a_delete_for_unmentioned_records() -> None:
    site = MemorySite({"Cost Center": [{"name": "Other - V", "cost_center_name": "Other", "company": "V"}]})
    plan = compute_plan([CC], site, site="s.localhost", requirements_hash=RH)
    assert all(i.action is not Action.DELETE for i in plan.items)
    assert [i.keel_id for i in plan.items] == ["cc-roads"]


def test_plan_hash_is_site_independent_and_ignores_none_items() -> None:
    a = MemorySite({"Budget": [{"name": "BUDGET-1", "cost_center": "Roads - V", "account": "5420 - Salt - V",
                                "docstatus": 1, "budget_amount": 1.0, "applicable_on_purchase_order": 1,
                                "modified": "x"}]})  # fmt: skip
    b = MemorySite({"Budget": [{"name": "BUDGET-99", "cost_center": "Roads - V", "account": "5420 - Salt - V",
                                "docstatus": 1, "budget_amount": 1.0, "applicable_on_purchase_order": 1,
                                "modified": "y"}]})  # fmt: skip
    pa = compute_plan([BUDGET], a, site="a.localhost", requirements_hash=RH)
    pb = compute_plan([BUDGET], b, site="b.localhost", requirements_hash=RH)
    assert pa.plan_hash == pb.plan_hash  # different names and modified, same change
    empty1 = compute_plan([], MemorySite(), site="a.localhost", requirements_hash=RH)
    none_only = compute_plan(
        [CC],
        MemorySite({"Cost Center": [{"name": "Roads - V", "cost_center_name": "Roads", "company": "V",
                                     "is_group": 0, "modified": "m"}]}),
        site="b.localhost",
        requirements_hash=RH,
    )  # fmt: skip
    assert empty1.plan_hash == none_only.plan_hash
    assert compute_plan([BUDGET], MemorySite(), site="a", requirements_hash=RH).plan_hash != pa.plan_hash


def test_resolve_implementation_uses_generated_and_refuses_a_different_written_block() -> None:
    spec = load_spec(EXAMPLE)
    gen = [obj("cc-roads", "Cost Center", {"cost_center_name": "Roads"}, {})]
    gen = [o.model_copy(update={"realises": frozenset({"dept-roads"})}) for o in gen]
    assert resolve_implementation(spec, gen) == tuple(gen)

    same = spec.model_copy(update={"implementation": Implementation(objects=tuple(gen))})
    assert resolve_implementation(same, gen) == tuple(gen)

    edited = gen[0].model_copy(update={"fields": {"disabled": True}})
    tampered = spec.model_copy(update={"implementation": Implementation(objects=(edited,))})
    with pytest.raises(ImplementationMismatch, match="cc-roads"):
        resolve_implementation(tampered, gen)


def test_render_shows_before_and_after() -> None:
    site = MemorySite(
        {"Budget": [{"name": "BUDGET-00009", "cost_center": "Roads - V", "account": "5420 - Salt - V",
                     "docstatus": 1, "budget_amount": 60000.0, "applicable_on_purchase_order": 1, "modified": "m"}]}
    )  # fmt: skip
    text = render(compute_plan([BUDGET, CC], site, site="s.localhost", requirements_hash=RH))
    assert "update Budget BUDGET-00009  [budget-roads]" in text
    assert "budget_amount: 60000.0 -> '64000.00'" in text
    assert "create Cost Center (new)  [cc-roads]" in text
    assert "counts: create 1, update 1, none 0, delete 0" in text
