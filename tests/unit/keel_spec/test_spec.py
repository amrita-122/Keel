"""keel_spec: loading, validation and hashes. Uses the synthetic example village, never case-001 content."""

from __future__ import annotations

import copy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import JsonValue

from keel_spec import ORGANIZATION_ID, SpecLoadError, load_spec, parse_yaml, plan_hash, requirements_hash
from keel_spec.models import Spec

EXAMPLE = Path(__file__).resolve().parents[3] / "packages/keel_spec/examples/example-village.yaml"


@pytest.fixture
def raw() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(EXAMPLE.read_text())
    return data


def build(data: dict[str, Any]) -> Spec:
    return parse_yaml(yaml.safe_dump(data, sort_keys=False))  # pyright: ignore[reportUnknownMemberType]


def rhash(data: dict[str, Any]) -> str:
    return requirements_hash(build(data))


# ---------------------------------------------------------------- loading


def test_example_loads() -> None:
    spec = load_spec(EXAMPLE)
    assert spec.client == "example-village"
    assert spec.requirements.budgets[0].amount == Decimal("18000.00")
    assert requirements_hash(spec).startswith("sha256:") and len(requirements_hash(spec)) == 71


@pytest.mark.parametrize(
    "payload",
    [
        "!!python/object/apply:os.system ['echo pwned']",
        "schema_version: !!python/object:builtins.object {}",
        "x: !!python/name:os.system",
    ],
)
def test_python_tags_rejected(payload: str) -> None:
    with pytest.raises(SpecLoadError, match="not valid spec YAML"):
        parse_yaml(payload)


def test_duplicate_key_rejected() -> None:
    text = EXAMPLE.read_text().replace("spec_version: 1\n", "spec_version: 1\nspec_version: 2\n")
    with pytest.raises(SpecLoadError, match="duplicate key 'spec_version'"):
        parse_yaml(text)


def test_duplicate_nested_key_rejected() -> None:
    text = EXAMPLE.read_text().replace("      amount: 18000.00\n", "      amount: 18000.00\n      amount: 1.00\n")
    with pytest.raises(SpecLoadError, match="duplicate key 'amount'"):
        parse_yaml(text)


def test_top_level_must_be_mapping() -> None:
    with pytest.raises(SpecLoadError, match="top level must be a mapping"):
        parse_yaml("- a\n- b\n")


def test_unknown_key_rejected(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["ammount"] = 5
    with pytest.raises(SpecLoadError, match="ammount"):
        build(raw)


def test_unquoted_account_number_rejected(raw: dict[str, Any]) -> None:
    raw["requirements"]["accounts"][1]["number"] = 5310
    with pytest.raises(SpecLoadError, match="number"):
        build(raw)


def test_float_amount_becomes_exact_decimal(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["amount"] = 2500.01
    assert build(raw).requirements.budgets[0].amount == Decimal("2500.01")


def test_three_decimal_places_rejected(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["amount"] = "10.005"
    with pytest.raises(SpecLoadError, match="decimal"):
        build(raw)


def test_unsupported_schema_version(raw: dict[str, Any]) -> None:
    raw["schema_version"] = 2
    with pytest.raises(SpecLoadError, match="schema_version"):
        build(raw)


# ---------------------------------------------------------------- validation


def _expect(raw: dict[str, Any], match: str) -> None:
    with pytest.raises(SpecLoadError, match=match):
        build(raw)


def test_budget_unknown_department(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["department"] = "dept-nope"
    _expect(raw, r"'dept-nope' is not a department")


def test_budget_reference_to_wrong_kind(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["department"] = "fund-general"
    _expect(raw, r"'fund-general' is not a department")


def test_budget_on_group_account(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["account"] = "acct-expenses"
    _expect(raw, "non-group expense account")


def test_duplicate_budget_key(raw: dict[str, Any]) -> None:
    dup = copy.deepcopy(raw["requirements"]["budgets"][0])
    dup["id"] = "budget-dup"
    raw["requirements"]["budgets"].append(dup)
    raw["provenance"]["budget-dup"] = raw["provenance"]["budget-library-books-2026"]
    _expect(raw, "2 budgets share")


def test_duplicate_id_across_kinds(raw: dict[str, Any]) -> None:
    raw["requirements"]["funds"][0]["id"] = "dept-roads"
    _expect(raw, "duplicate requirement id 'dept-roads'")


def test_parent_must_be_group(raw: dict[str, Any]) -> None:
    raw["requirements"]["accounts"][2]["parent"] = "acct-books"
    _expect(raw, "not a group account")


def test_duplicate_account_number(raw: dict[str, Any]) -> None:
    raw["requirements"]["accounts"][2]["number"] = "5310"
    _expect(raw, "account number '5310' is used 2 times")


def test_empty_checked_at(raw: dict[str, Any]) -> None:
    raw["requirements"]["budgets"][0]["checked_at"] = []
    _expect(raw, "checked_at")


def test_last_tier_must_be_unbounded(raw: dict[str, Any]) -> None:
    raw["requirements"]["approval_rules"][0]["tiers"][1]["up_to"] = 50000
    _expect(raw, "last tier must have no upper bound")


def test_tiers_must_increase(raw: dict[str, Any]) -> None:
    tiers = raw["requirements"]["approval_rules"][0]["tiers"]
    tiers.insert(1, {"up_to": 500, "approver_roles": ["role-supervisor"]})
    _expect(raw, "strictly increase")


def test_middle_tier_unbounded(raw: dict[str, Any]) -> None:
    tiers = raw["requirements"]["approval_rules"][0]["tiers"]
    tiers.insert(1, {"up_to": None, "approver_roles": ["role-supervisor"]})
    _expect(raw, "only the last tier")


def test_tier_unknown_role(raw: dict[str, Any]) -> None:
    raw["requirements"]["approval_rules"][0]["tiers"][0]["approver_roles"] = ["role-ghost"]
    _expect(raw, "'role-ghost' is not a role")


def test_missing_provenance(raw: dict[str, Any]) -> None:
    del raw["provenance"]["dept-roads"]
    _expect(raw, "requirements without provenance: dept-roads")


def test_provenance_for_unknown_id(raw: dict[str, Any]) -> None:
    raw["provenance"]["dept-ghost"] = raw["provenance"]["dept-roads"]
    _expect(raw, "provenance for unknown requirement ids: dept-ghost")


def test_answered_question_needs_answer(raw: dict[str, Any]) -> None:
    raw["open_questions"][0]["status"] = "answered"
    _expect(raw, "an answer is required")


def test_implementation_must_realise_known_ids(raw: dict[str, Any]) -> None:
    raw["implementation"] = {
        "objects": [{"keel_id": "cc-x", "doctype": "D", "natural_key": {"n": "x"}, "realises": ["dept-ghost"]}]
    }
    _expect(raw, "realises unknown requirement ids: dept-ghost")


def test_bad_id_format(raw: dict[str, Any]) -> None:
    raw["requirements"]["funds"][0]["id"] = "Fund General"
    _expect(raw, "pattern")


# ---------------------------------------------------------------- requirements hash


def _set(data: dict[str, Any], path: str, value: Any) -> dict[str, Any]:
    out = copy.deepcopy(data)
    node: Any = out
    *parents, last = path.split(".")
    for p in parents:
        node = node[int(p)] if p.isdigit() else node[p]
    node[int(last) if last.isdigit() else last] = value
    return out


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("requirements.budgets.0.amount", 18000.01),
        ("requirements.budgets.0.annual_overrun", "warn"),
        ("requirements.budgets.1.checked_at", ["purchase_order"]),
        ("requirements.approval_rules.0.tiers.0.up_to", 2500),
        ("requirements.approval_rules.0.self_approval_allowed", True),
        ("requirements.approval_rules.0.amount_includes_tax", False),
        ("requirements.roles.0.may.purchase_order", ["read", "create", "write", "submit"]),
        ("requirements.organization.currency", "USD"),
        ("requirements.departments.1.name", "Roads and Bridges"),
    ],
)
def test_requirements_change_changes_hash(raw: dict[str, Any], path: str, value: Any) -> None:
    assert rhash(_set(raw, path, value)) != rhash(raw)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (
            "implementation",
            {
                "objects": [
                    {
                        "keel_id": "cc-library",
                        "doctype": "Cost Center",
                        "natural_key": {"cost_center_name": "Library"},
                        "fields": {"is_group": 0},
                        "realises": ["dept-library"],
                    }
                ]
            },
        ),
        ("spec_version", 7),
        ("provenance.dept-roads.status", "assumed"),
        ("open_questions", []),
    ],
)
def test_non_requirement_change_keeps_hash(raw: dict[str, Any], path: str, value: Any) -> None:
    assert rhash(_set(raw, path, value)) == rhash(raw)


def test_hash_ignores_list_and_set_order(raw: dict[str, Any]) -> None:
    shuffled = copy.deepcopy(raw)
    req = shuffled["requirements"]
    req["budgets"].reverse()
    req["accounts"].reverse()
    req["roles"].reverse()
    req["budgets"][1]["checked_at"].reverse()
    req["roles"][2]["may"]["purchase_order"].reverse()
    assert rhash(shuffled) == rhash(raw)


def test_tier_order_is_meaningful(raw: dict[str, Any]) -> None:
    raw["requirements"]["approval_rules"][0]["tiers"].reverse()
    _expect(raw, "last tier must have no upper bound")


def test_numeric_spelling_does_not_change_hash(raw: dict[str, Any]) -> None:
    assert rhash(_set(raw, "requirements.budgets.0.amount", "18000")) == rhash(raw)


# ---------------------------------------------------------------- plan hash


def test_plan_hash_order_free_and_value_sensitive() -> None:
    a: dict[str, JsonValue] = {"keel_id": "b-1", "op": "update", "fields": {"budget_amount": "100.00"}}
    b: dict[str, JsonValue] = {"keel_id": "cc-1", "op": "create", "fields": {"cost_center_name": "Roads"}}
    assert plan_hash([a, b]) == plan_hash([b, a])
    assert plan_hash([a, b]) != plan_hash([{**a, "fields": {"budget_amount": "100.01"}}, b])


@pytest.mark.parametrize("changes", [[{"op": "create"}], [{"keel_id": "x"}, {"keel_id": "x"}], [{"keel_id": 3}]])
def test_plan_hash_needs_unique_keel_ids(changes: list[dict[str, Any]]) -> None:
    with pytest.raises(ValueError, match="unique string keel_id"):
        plan_hash(changes)


def test_organization_is_a_reserved_requirement_id(raw: dict[str, Any]) -> None:
    spec = load_spec(EXAMPLE)
    assert spec.requirements.ids()[ORGANIZATION_ID] == "organization"
    assert ORGANIZATION_ID not in spec.provenance  # provenance for it is optional
    ok = copy.deepcopy(raw)
    ok["implementation"] = {
        "objects": [
            {"keel_id": "erp-company", "doctype": "D", "natural_key": {"n": "x"}, "realises": [ORGANIZATION_ID]}
        ]
    }
    assert build(ok).implementation.objects[0].realises == {ORGANIZATION_ID}
    raw["requirements"]["departments"][0]["id"] = ORGANIZATION_ID
    _expect(raw, "reserved for the organization block")
