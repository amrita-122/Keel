"""Canonical JSON and hashes (brief §6, §7; ADR 0003, ADR 0004).

- requirements hash: over the requirements layer only. Provenance, open questions, the implementation layer and
  `spec_version` are outside it, so Keel changing the implementation never changes it, and only a human (gate 1) can.
- plan hash: over the canonical desired changes (Keel ids and desired field values), so the same change hashes the
  same on scratch and on live.

Canonical form: `model_dump(mode="json")` (Decimals become strings like "2500.00", dates ISO strings), sets and
id-keyed collections sorted, then JSON with sorted keys and no whitespace. Reordering items in the YAML file does not
change a hash; changing any value does.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence

from pydantic import JsonValue

from keel_spec.models import Requirements, Spec

_ORDER_FREE_LISTS = {"fiscal_years", "accounts", "departments", "funds", "budgets", "roles", "approval_rules"}


def canonical_json(value: JsonValue) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256(value: JsonValue) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _sort_key(item: JsonValue) -> str:
    if isinstance(item, dict) and isinstance(item.get("id"), str):
        return str(item["id"])
    return canonical_json(item)


def canonical_requirements(requirements: Requirements) -> JsonValue:
    data = requirements.model_dump(mode="json")
    for key in _ORDER_FREE_LISTS:
        data[key] = sorted(data[key], key=_sort_key)
    return _sort_sets(data)


def _sort_sets(value: JsonValue) -> JsonValue:
    """frozensets dump as lists in arbitrary order; sort every list of scalars. Ordered lists (tiers) hold dicts."""
    if isinstance(value, dict):
        return {k: _sort_sets(v) for k, v in value.items()}
    if isinstance(value, list):
        items = [_sort_sets(v) for v in value]
        if all(isinstance(v, str | int | float | bool) or v is None for v in items):
            return sorted(items, key=canonical_json)
        return items
    return value


def requirements_hash(spec: Spec | Requirements) -> str:
    requirements = spec.requirements if isinstance(spec, Spec) else spec
    return sha256(canonical_requirements(requirements))


def plan_hash(desired_changes: Sequence[Mapping[str, JsonValue]]) -> str:
    """Hash of a plan's desired changes. Each change must carry a unique `keel_id`; the order of changes does not
    matter. Values inside a change are hashed as given, so the caller (keel_config) must produce them canonically."""
    ids = [c.get("keel_id") for c in desired_changes]
    if any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):  # pyright: ignore[reportUnhashable]
        raise ValueError("every desired change needs a unique string keel_id")
    ordered = sorted((dict(c) for c in desired_changes), key=lambda c: str(c["keel_id"]))
    return sha256(ordered)  # pyright: ignore[reportArgumentType]
