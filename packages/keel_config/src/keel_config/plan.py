"""Plan and read-only diff (brief §6 config engine; Phase 2 step 2.4).

Input: the implementation objects for a spec, already in dependency order (the ERPNext mapping in keel_erpnext
decides doctypes, fields and order). For each object the engine looks the site up by the object's natural key:
- no match → `create` with every desired field;
- one match → `update` with only the fields whose stored value differs, or `none` if nothing differs;
- several matches → AmbiguousMatch: the site does not identify the object uniquely, so no plan is made (a human
  decides which record is Keel's).

The engine never writes. The ERPNext name found for each Keel id is the per-site id map (brief §6, §19 #33): it is
looked up by natural key on every run, so a Budget renamed by `revise_budget` is still found. Storing the map
durably comes with the operations log (step 2.5).

`delete` exists as an action only so a plan can carry explicit, human-approved deletes later. The diff never
produces one: an object on the site that the spec does not mention is left alone.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any, Protocol, cast

from pydantic import JsonValue

from keel_erpnext import mismatched_fields
from keel_erpnext.mapping import Unsupported
from keel_erpnext.reader import ErpReader
from keel_erpnext.rules import SETUP_WIZARD, check_plan, check_setup
from keel_spec import plan_hash
from keel_spec.models import ImplementationObject, Spec


class PlanError(Exception):
    """Base class for every reason a plan cannot be made. The run goes to needs_human; nothing is guessed."""


class AmbiguousMatch(PlanError):
    def __init__(self, keel_id: str, doctype: str, names: Sequence[str]) -> None:
        shown = ", ".join(sorted(names)[:5]) + (" ..." if len(names) > 5 else "")
        super().__init__(f"{keel_id}: {len(names)} {doctype} records match its natural key ({shown})")
        self.keel_id = keel_id
        self.names = tuple(names)


class ImplementationMismatch(PlanError):
    """The spec carries an implementation block that differs from the one generated from its requirements."""


class InvalidObjects(PlanError):
    """The object list itself is unusable (duplicate Keel ids)."""


class Action(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    NONE = "none"
    DELETE = "delete"


class SiteReader(Protocol):
    """Read-only view of one site. `find` returns the names of every record matching all natural-key fields."""

    def find(self, doctype: str, natural_key: Mapping[str, JsonValue]) -> list[str]: ...

    def get(self, doctype: str, name: str) -> Mapping[str, Any]: ...

    def count(self, doctype: str, filters: Mapping[str, JsonValue]) -> int: ...


__all__ = ["ErpReader"]  # the ERPNext implementation of SiteReader lives in keel_erpnext.reader


@dataclass(frozen=True)
class PlanItem:
    step: int
    keel_id: str
    doctype: str
    action: Action
    natural_key: Mapping[str, JsonValue]
    desired: Mapping[str, JsonValue]
    """Fields to write: all desired fields for create, only the differing ones for update, empty for none."""
    name: str | None = None
    """ERPNext name of the matched record (None for create)."""
    before: Mapping[str, Any] = field(default_factory=dict[str, Any])
    """Stored values of the fields in `desired`, as read (the expected before-values for compare-and-set)."""
    expected_modified: str | None = None
    realises: frozenset[str] = frozenset()
    via: str | None = None
    """Whitelisted method apply must use instead of a plain update (e.g. revise_budget for a submitted Budget)."""

    def desired_change(self) -> dict[str, JsonValue]:
        """Site-independent form for the plan hash: no ERPNext name, no `modified`, no before-values."""
        return {
            "keel_id": self.keel_id,
            "doctype": self.doctype,
            "action": self.action.value,
            "natural_key": dict(self.natural_key),
            "fields": dict(self.desired),
        }


@dataclass(frozen=True)
class Plan:
    site: str
    requirements_hash: str
    items: tuple[PlanItem, ...]
    unsupported: tuple[Unsupported, ...] = ()
    """Requirements the mapping could not realise. Any entry blocks apply until a human answers it."""

    @property
    def blocked(self) -> bool:
        return any(u.blocking for u in self.unsupported)

    @property
    def plan_hash(self) -> str:
        """Over the changes only: an all-"none" plan hashes the same everywhere."""
        return plan_hash([i.desired_change() for i in self.items if i.action is not Action.NONE])

    @property
    def changes(self) -> tuple[PlanItem, ...]:
        return tuple(i for i in self.items if i.action is not Action.NONE)

    def counts(self) -> dict[str, int]:
        c = Counter(i.action.value for i in self.items)
        return {a.value: c.get(a.value, 0) for a in Action}


def resolve_implementation(spec: Spec, generated: Sequence[ImplementationObject]) -> tuple[ImplementationObject, ...]:
    """The objects to plan with. Always the generated ones (approved 2026-12-06): a hand-written implementation
    block in the spec is accepted only if it says exactly the same thing, so it can never bypass the mapping."""
    written = spec.implementation.objects
    if written:
        want = {o.keel_id: o for o in generated}
        have = {o.keel_id: o for o in written}
        if want != have:
            differ = sorted(k for k in want.keys() | have.keys() if want.get(k) != have.get(k))
            raise ImplementationMismatch(
                "the spec's implementation block differs from the mapping for: " + ", ".join(differ[:10])
            )
    return tuple(generated)


def compute_plan(
    objects: Sequence[ImplementationObject],
    reader: SiteReader,
    *,
    site: str,
    requirements_hash: str,
    unsupported: Sequence[Unsupported] = (),
    protected_roles: frozenset[str] = frozenset(),
    setup: Mapping[str, JsonValue] | None = None,
    setup_gap: str = "",
) -> Plan:
    """Read-only diff of `objects` (in dependency order) against the site behind `reader`, then the stage-1 plan
    rules (keel_erpnext.rules): rule refusals are added to `unsupported` and block the plan.

    Empty site (rule R5): if the plan creates the Company and the site's setup is not complete, the plan is that one
    item, made through the setup wizard with the `setup` answers; everything else is planned after it is applied."""
    dupes = sorted(k for k, n in Counter(o.keel_id for o in objects).items() if n > 1)
    if dupes:
        raise InvalidObjects("duplicate keel_id in implementation objects: " + ", ".join(dupes))
    items = tuple(_diff_one(step, obj, reader) for step, obj in enumerate(objects, 1))
    boot = check_setup(items, reader, setup=setup, gap=setup_gap)
    if isinstance(boot, Unsupported):
        unsupported = (*unsupported, boot)
    elif boot is not None:
        company = next(i for i in items if i.keel_id == boot.keel_id)
        items = (replace(company, desired=boot.desired, via=SETUP_WIZARD),)
        unsupported = (*unsupported, boot.note)
    result = check_plan(items, reader, protected_roles=protected_roles)
    items = tuple(replace(i, via=result.via[i.keel_id]) if i.keel_id in result.via else i for i in items)
    return Plan(
        site=site,
        requirements_hash=requirements_hash,
        items=items,
        unsupported=(*unsupported, *result.refusals),
    )


def _diff_one(step: int, obj: ImplementationObject, reader: SiteReader) -> PlanItem:
    common: dict[str, Any] = {
        "step": step,
        "keel_id": obj.keel_id,
        "doctype": obj.doctype,
        "natural_key": obj.natural_key,
        "realises": obj.realises,
    }
    names = reader.find(obj.doctype, obj.natural_key)
    if not names:
        if obj.if_absent == "ignore":
            return PlanItem(action=Action.NONE, desired={}, **common)
        return PlanItem(action=Action.CREATE, desired={**obj.natural_key, **obj.create_only, **obj.fields}, **common)
    if len(names) > 1:
        raise AmbiguousMatch(obj.keel_id, obj.doctype, names)
    name = names[0]
    stored = reader.get(obj.doctype, name)
    changed = sorted(mismatched_fields(obj.fields, stored))
    modified = stored.get("modified")
    return PlanItem(
        action=Action.UPDATE if changed else Action.NONE,
        desired={k: obj.fields[k] for k in changed},
        name=name,
        before={k: stored.get(k) for k in changed},
        expected_modified=str(modified) if modified is not None else None,
        **common,
    )


def render(plan: Plan) -> str:
    """Human-readable diff for the CLI (gate 2 shows the same content in the dashboard later)."""
    lines = [
        f"site: {plan.site}",
        f"requirements hash: {plan.requirements_hash}",
        f"plan hash: {plan.plan_hash}",
        "counts: " + ", ".join(f"{k} {v}" for k, v in plan.counts().items()),
        "",
    ]
    blocking = [u for u in plan.unsupported if u.blocking]
    notes = [u for u in plan.unsupported if not u.blocking]
    if blocking:
        lines.append(f"BLOCKED: {len(blocking)} item(s) need an answer before apply")
        lines += [f"  - {u.requirement_id} [{u.kind}]: {u.reason} (evidence: {u.evidence})" for u in blocking]
        lines.append("")
    if notes:
        lines.append(f"REPORTED (not enforced, does not block): {len(notes)}")
        lines += [f"  - {u.requirement_id}: {u.reason} (evidence: {u.evidence})" for u in notes]
        lines.append("")
    for i in plan.items:
        target = i.name or ("(new)" if i.action is Action.CREATE else "(absent, nothing to change)")
        how = f"  via {i.via}" if i.via else ""
        lines.append(f"{i.step:>3} {i.action.value:<6} {i.doctype} {target}  [{i.keel_id}]{how}")
        for key, value in i.desired.items():
            if i.action is Action.UPDATE:
                lines.append(f"      {key}: {_brief(i.before.get(key), value)!r} -> {value!r}")
            elif i.action is Action.CREATE:
                lines.append(f"      {key}: {value!r}")
    return "\n".join(lines)


def _brief(before: object, desired: JsonValue) -> object:
    """For child tables, show only the columns Keel manages (the keys of the desired rows), not ERPNext's row
    metadata (name, owner, creation...)."""
    if not isinstance(desired, list) or not isinstance(before, list):
        return before
    stored = cast(list[Any], before)
    keys: set[str] = set()
    for row in desired:
        if isinstance(row, dict):
            keys |= set(row)
    out: list[Any] = []
    for r in stored:
        out.append({k: cast(dict[str, Any], r).get(k) for k in sorted(keys)} if isinstance(r, dict) else r)
    return out
