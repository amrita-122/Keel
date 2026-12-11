"""Plan validation rules from stage 1 (brief §6, Phase 2 step 2.4b). They run on the plan, with site reads.

- R1 never remove a workflow state that documents are in (stage-1 row 13: the workflow saves without a warning, and
  every document left in the removed state can no longer be edited or submitted, even by Administrator).
- R2 never set `allow_self_approval = 0` on the submit transition (stage-1 row 6 and gotcha: it blocks the
  creator from submitting at all).
- R3 a change to a submitted Budget outside its allow-on-submit fields goes through `revise_budget` (stage-1 row 10,
  D-14; allow-on-submit fields read from scratch DocType metadata 2026-12-07). Not a refusal: the item is marked.
- R4 a protected role is never granted or widened (brief §6 escalation rules): no permission flag of a protected
  role may go from 0 to 1.
- R5 an empty site (System Settings `setup_complete = 0`) is set up first, through the setup wizard, and nothing
  else is planned until that is applied (`check_setup`). Plans made against an empty site are wrong for everything
  the wizard creates (the first fiscal year, the chart of accounts, the root cost centres), so they are not made.

"Put the fund on PO item rows" (stage-1 row 4) concerns how documents are created, not configuration: it belongs to
the scenario builder (stage 3), not to a config plan.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

from pydantic import JsonValue

from keel_erpnext.mapping import PERM_FLAGS, Unsupported

BUDGET_ALLOW_ON_SUBMIT = frozenset(
    {
        "action_if_annual_budget_exceeded_on_mr",
        "action_if_accumulated_monthly_budget_exceeded_on_mr",
        "action_if_annual_budget_exceeded_on_po",
        "action_if_accumulated_monthly_budget_exceeded_on_po",
        "action_if_annual_budget_exceeded",
        "action_if_accumulated_monthly_budget_exceeded",
    }
)
REVISE_BUDGET = "erpnext.accounts.doctype.budget.budget.revise_budget"
SETUP_WIZARD = "frappe.desk.page.setup_wizard.setup_wizard.setup_complete"
SYSTEM_SETTINGS = "System Settings"


class Change(Protocol):
    """What a rule needs from a plan item (keel_config.PlanItem has these attributes)."""

    @property
    def keel_id(self) -> str: ...
    @property
    def doctype(self) -> str: ...
    @property
    def action(self) -> str: ...
    @property
    def natural_key(self) -> Mapping[str, JsonValue]: ...
    @property
    def desired(self) -> Mapping[str, JsonValue]: ...
    @property
    def before(self) -> Mapping[str, Any]: ...


class CountReader(Protocol):
    def count(self, doctype: str, filters: Mapping[str, JsonValue]) -> int: ...


class DocReader(Protocol):
    def get(self, doctype: str, name: str) -> Mapping[str, Any]: ...


def setup_complete(reader: DocReader) -> bool:
    return bool(int(reader.get(SYSTEM_SETTINGS, SYSTEM_SETTINGS).get("setup_complete") or 0))


@dataclass(frozen=True)
class Setup:
    """R5 outcome for an empty site: the plan is the Company create alone, made through the setup wizard."""

    keel_id: str
    desired: Mapping[str, JsonValue]
    note: Unsupported


def check_setup(
    changes: Sequence[Change], reader: DocReader, *, setup: Mapping[str, JsonValue] | None, gap: str
) -> Setup | Unsupported | None:
    """R5. None when the site is set up (or the plan creates no Company, so it is not an empty-site build);
    a blocking Unsupported when the site is empty and the spec lacks what the wizard needs."""
    company = [c for c in changes if c.doctype == "Company" and c.action == "create"]
    if not company or setup_complete(reader):
        return None
    if setup is None or len(company) != 1:
        reason = gap or "an empty site can be set up for one company only"
        return Unsupported("organization", "spec_gap", reason, "stage1-findings row 8 (P08)")
    return Setup(
        keel_id=company[0].keel_id,
        desired=dict(setup),
        note=Unsupported(
            "organization",
            "reported",
            "the site is empty: this plan only runs ERPNext's setup wizard (company, chart of accounts, first fiscal "
            "year). Apply it, then plan again for the rest of the spec",
            "stage1-findings row 8 (P08); plan rule R5",
        ),
    )


@dataclass(frozen=True)
class RuleResult:
    refusals: tuple[Unsupported, ...] = ()
    via: Mapping[str, str] = field(default_factory=dict[str, str])
    """keel_id → the whitelisted method apply must use instead of a plain update."""


def check_plan(changes: Sequence[Change], reader: CountReader, *, protected_roles: frozenset[str]) -> RuleResult:
    refusals: list[Unsupported] = []
    via: dict[str, str] = {}
    for c in changes:
        if c.action not in ("create", "update"):
            continue
        if c.doctype == "Workflow":
            refusals += _r1_states_with_documents(c, reader)
            refusals += _r2_submit_self_approval(c)
        elif c.doctype == "Budget" and c.action == "update" and c.natural_key.get("docstatus") == 1:
            if set(c.desired) - BUDGET_ALLOW_ON_SUBMIT:
                via[c.keel_id] = REVISE_BUDGET
        elif c.doctype == "Custom DocPerm" and c.natural_key.get("role") in protected_roles:
            refusals += _r4_protected(c)
    return RuleResult(refusals=tuple(refusals), via=via)


def _rows(value: Any) -> list[Mapping[str, Any]]:
    return [cast(Mapping[str, Any], r) for r in cast(list[Any], value)] if isinstance(value, list) else []


def _r1_states_with_documents(c: Change, reader: CountReader) -> list[Unsupported]:
    if c.action != "update" or "states" not in c.desired:
        return []
    removed = {str(r.get("state")) for r in _rows(c.before.get("states"))} - {
        str(r.get("state")) for r in _rows(c.desired["states"])
    }
    document_type = c.natural_key.get("document_type")
    if not removed or not isinstance(document_type, str):
        return []
    stranded = {s: reader.count(document_type, {"workflow_state": s}) for s in sorted(removed)}
    if not any(stranded.values()):
        return []
    detail = ", ".join(f"{n} in {s!r}" for s, n in stranded.items() if n)
    return [
        Unsupported(
            c.keel_id,
            "plan_rule",
            f"the plan removes workflow states that {document_type} documents are in ({detail}); they could no "
            "longer be edited or submitted. Move or finish those documents first, or keep the states",
            "stage1-findings row 13 (P13)",
        )
    ]


def _r2_submit_self_approval(c: Change) -> list[Unsupported]:
    transitions = _rows(c.desired.get("transitions"))
    targets = {r.get("next_state") for r in transitions}
    initial = {r.get("state") for r in transitions} - targets
    bad = [r for r in transitions if r.get("state") in initial and not r.get("allow_self_approval")]
    if not bad:
        return []
    shown = ", ".join(f"{r.get('state')} -> {r.get('action')} ({r.get('allowed')})" for r in bad)
    return [
        Unsupported(
            c.keel_id,
            "plan_rule",
            f"allow_self_approval is off on the submit transition ({shown}); creators could not submit at all",
            "stage1-findings row 6 (P06) and gotcha",
        )
    ]


def _r4_protected(c: Change) -> list[Unsupported]:
    # `desired` of an update holds only the changed flags, and `before` their stored values.
    widened = [f for f in PERM_FLAGS if c.desired.get(f) and (c.action == "create" or not c.before.get(f))]
    if not widened:
        return []
    return [
        Unsupported(
            c.keel_id,
            "plan_rule",
            f"role {c.natural_key.get('role')!r} is protected; Keel never grants it {', '.join(widened)} on "
            f"{c.natural_key.get('parent')}",
            "brief §6 escalation rules",
        )
    ]
