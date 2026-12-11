"""Spec models (brief §6). Pydantic v2, strict about unknown keys, frozen once loaded.

Layers:
- `requirements`: what the client asked for. Only a human changes it (gate 1). Covered by the requirements hash.
- `implementation`: the ERPNext objects that realise the requirements. Keel may change it on scratch sites.
- `provenance`: where each requirement came from, and whether it is assumed or confirmed.
- `open_questions`: contradictions, gaps and unsupported requirements, never guessed.

This module knows no ERPNext doctype or field names. The implementation layer is a generic container; what goes
into it is decided by keel_config and checked by keel_erpnext.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Hashable, Iterable, Sequence
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, JsonValue, model_validator

SCHEMA_VERSION = 1
ORGANIZATION_ID = "organization"
"""Reserved requirement id for the `organization` block, which has no id of its own. Implementation objects that
realise it (the Company) name it in `realises`; no other requirement may use this id."""

KeelId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Money = Annotated[
    Decimal, Field(ge=0, decimal_places=2, max_digits=15), AfterValidator(lambda d: d.quantize(Decimal("0.01")))
]
"""Non-negative, at most 2 decimals, always stored with exactly 2 (so 18000 and 18000.00 hash the same)."""
NonEmpty = Annotated[str, Field(min_length=1, max_length=200)]


class _HasId(Protocol):
    @property
    def id(self) -> str: ...


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


# ---------------------------------------------------------------- requirements


def _iana_zone(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"{value!r} is not an IANA time zone name (e.g. America/Toronto)") from None
    return value


class Organization(_Model):
    name: NonEmpty
    abbreviation: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,10}$")]
    country: NonEmpty
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    timezone: Annotated[str | None, AfterValidator(_iana_zone)] = None
    """IANA name. Needed only to set up an empty site (ERPNext's setup wizard requires it); optional otherwise."""


class FiscalYear(_Model):
    id: KeelId
    start: dt.date
    end: dt.date

    @model_validator(mode="after")
    def _ordered(self) -> FiscalYear:
        if self.end <= self.start:
            raise ValueError(f"fiscal year {self.id}: end {self.end} is not after start {self.start}")
        return self


class RootType(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"


class Account(_Model):
    id: KeelId
    number: NonEmpty
    name: NonEmpty
    root_type: RootType
    is_group: bool = False
    parent: KeelId | None = None
    """Keel id of a group account in this spec, or None for a top-level account."""


class Department(_Model):
    id: KeelId
    code: NonEmpty
    name: NonEmpty


class Fund(_Model):
    id: KeelId
    code: NonEmpty
    name: NonEmpty


class OverrunAction(StrEnum):
    STOP = "stop"
    WARN = "warn"
    IGNORE = "ignore"


class CheckedAt(StrEnum):
    """Stages at which a budget is checked."""

    MATERIAL_REQUEST = "material_request"
    PURCHASE_ORDER = "purchase_order"
    ACTUAL_EXPENSE = "actual_expense"


class Budget(_Model):
    id: KeelId
    fiscal_year: KeelId
    department: KeelId
    account: KeelId
    fund: KeelId | None = None
    amount: Money
    annual_overrun: OverrunAction
    monthly_overrun: OverrunAction = OverrunAction.IGNORE
    checked_at: frozenset[CheckedAt] = Field(min_length=1)


class Action(StrEnum):
    READ = "read"
    CREATE = "create"
    WRITE = "write"
    SUBMIT = "submit"
    CANCEL = "cancel"


class PurchasingDocument(StrEnum):
    """The managed purchasing documents (brief §6 managed scope)."""

    MATERIAL_REQUEST = "material_request"
    PURCHASE_ORDER = "purchase_order"
    PURCHASE_RECEIPT = "purchase_receipt"
    PURCHASE_INVOICE = "purchase_invoice"
    BUDGET = "budget"


class Role(_Model):
    id: KeelId
    name: NonEmpty
    description: str = ""
    may: dict[PurchasingDocument, frozenset[Action]] = Field(
        default_factory=dict[PurchasingDocument, frozenset[Action]]
    )
    protected: bool = False
    """A protected role is never granted or widened by Keel (brief §6 escalation rules)."""


class ApproverScope(StrEnum):
    ANY = "any"
    OWN_DEPARTMENT = "own_department"
    """Needs per-person User Permissions, which Keel never writes (ADR 0008): reported, not enforced."""


class ApprovalTier(_Model):
    up_to: Money | None
    """Inclusive upper bound of the tier; None means no upper bound (only allowed on the last tier)."""
    approver_roles: frozenset[KeelId] = Field(min_length=1)
    approver_scope: ApproverScope = ApproverScope.ANY


class ApprovalRule(_Model):
    id: KeelId
    document: PurchasingDocument
    amount_includes_tax: bool
    tiers: tuple[ApprovalTier, ...] = Field(min_length=1)
    self_approval_allowed: bool
    higher_tier_may_approve: bool

    @model_validator(mode="after")
    def _tiers_ascending(self) -> ApprovalRule:
        *bounded, last = self.tiers
        if last.up_to is not None:
            raise ValueError(f"approval rule {self.id}: the last tier must have no upper bound (up_to: null)")
        limits = [t.up_to for t in bounded]
        if any(limit is None for limit in limits):
            raise ValueError(f"approval rule {self.id}: only the last tier may have no upper bound")
        bounds = [limit for limit in limits if limit is not None]
        if any(a >= b for a, b in zip(bounds, bounds[1:], strict=False)):
            raise ValueError(f"approval rule {self.id}: tier limits must strictly increase")
        return self


class Requirements(_Model):
    organization: Organization
    fiscal_years: tuple[FiscalYear, ...] = Field(min_length=1)
    accounts: tuple[Account, ...] = ()
    departments: tuple[Department, ...] = ()
    funds: tuple[Fund, ...] = ()
    budgets: tuple[Budget, ...] = ()
    roles: tuple[Role, ...] = ()
    approval_rules: tuple[ApprovalRule, ...] = ()

    def ids(self) -> dict[str, str]:
        """Every requirement id mapped to its kind. Raises on a duplicate id."""
        groups: dict[str, Sequence[_HasId]] = {
            "fiscal_year": self.fiscal_years,
            "account": self.accounts,
            "department": self.departments,
            "fund": self.funds,
            "budget": self.budgets,
            "role": self.roles,
            "approval_rule": self.approval_rules,
        }
        out: dict[str, str] = {ORGANIZATION_ID: "organization"}
        for kind, items in groups.items():
            for item in items:
                if item.id in out:
                    what = "reserved for the organization block" if item.id == ORGANIZATION_ID else out[item.id]
                    raise ValueError(f"duplicate requirement id {item.id!r} ({what} and {kind})")
                out[item.id] = kind
        return out

    @model_validator(mode="after")
    def _references(self) -> Requirements:
        ids = self.ids()
        errors: list[str] = []

        def ref(owner: str, value: str | None, kind: str) -> None:
            if value is not None and ids.get(value) != kind:
                errors.append(f"{owner}: {value!r} is not a {kind} in this spec")

        accounts = {a.id: a for a in self.accounts}
        for a in self.accounts:
            ref(f"account {a.id}.parent", a.parent, "account")
            if a.parent in accounts and not accounts[a.parent].is_group:
                errors.append(f"account {a.id}: parent {a.parent!r} is not a group account")
            if a.parent in accounts and accounts[a.parent].root_type != a.root_type:
                errors.append(f"account {a.id}: root_type differs from its parent {a.parent!r}")
        for n, number in _duplicates(a.number for a in self.accounts):
            errors.append(f"account number {number!r} is used {n} times")
        for n, code in _duplicates(d.code for d in self.departments):
            errors.append(f"department code {code!r} is used {n} times")
        for n, code in _duplicates(f.code for f in self.funds):
            errors.append(f"fund code {code!r} is used {n} times")

        for b in self.budgets:
            ref(f"budget {b.id}.fiscal_year", b.fiscal_year, "fiscal_year")
            ref(f"budget {b.id}.department", b.department, "department")
            ref(f"budget {b.id}.account", b.account, "account")
            ref(f"budget {b.id}.fund", b.fund, "fund")
            acct = accounts.get(b.account)
            if acct is not None and (acct.is_group or acct.root_type is not RootType.EXPENSE):
                errors.append(f"budget {b.id}: account {b.account!r} must be a non-group expense account")
        for n, key in _duplicates((b.fiscal_year, b.department, b.account, b.fund) for b in self.budgets):
            errors.append(f"{n} budgets share fiscal year, department, account and fund {key}")

        for r in self.approval_rules:
            for i, tier in enumerate(r.tiers, 1):
                for role in sorted(tier.approver_roles):
                    ref(f"approval rule {r.id} tier {i}", role, "role")
        for n, doc in _duplicates(r.document for r in self.approval_rules):
            errors.append(f"{n} approval rules for the same document {doc.value!r}")

        if errors:
            raise ValueError("; ".join(errors))
        return self


def _duplicates[T: Hashable](values: Iterable[T]) -> list[tuple[int, T]]:
    counts = Counter(values)
    return [(n, v) for v, n in counts.items() if n > 1]


# ---------------------------------------------------------------- provenance and open questions


class SourceKind(StrEnum):
    WORKBOOK_CELL = "workbook_cell"
    DOCUMENT_TEXT = "document_text"
    TICKET = "ticket"
    HUMAN_ANSWER = "human_answer"


class Source(_Model):
    kind: SourceKind
    document: NonEmpty
    """File name, ticket id, or open-question id for a human answer."""
    location: NonEmpty
    """Sheet and cell (e.g. "Approval Authority!C5"), section number, or similar."""
    quote: str = ""


class Provenance(_Model):
    sources: tuple[Source, ...] = Field(min_length=1)
    status: Literal["assumed", "confirmed"]


class OpenQuestion(_Model):
    id: KeelId
    question: NonEmpty
    about: frozenset[KeelId] = frozenset()
    status: Literal["open", "answered"] = "open"
    answer: str = ""

    @model_validator(mode="after")
    def _answer_matches_status(self) -> OpenQuestion:
        if (self.status == "answered") != bool(self.answer):
            raise ValueError(f"open question {self.id}: an answer is required exactly when status is 'answered'")
        return self


# ---------------------------------------------------------------- implementation layer


class ImplementationObject(_Model):
    """One ERPNext object Keel manages. Generic here; keel_config decides doctypes and fields."""

    keel_id: KeelId
    doctype: NonEmpty
    natural_key: dict[str, JsonValue] = Field(min_length=1)
    fields: dict[str, JsonValue] = Field(default_factory=dict[str, JsonValue])
    create_only: dict[str, JsonValue] = Field(default_factory=dict[str, JsonValue])
    """Sent only when the object is created (e.g. a name-giving field); never compared or updated afterwards."""
    if_absent: Literal["create", "ignore"] = "create"
    """`ignore`: when no record matches, there is nothing to change (used for "this role has no access" rows)."""
    realises: frozenset[KeelId] = Field(min_length=1)
    """Requirement ids this object implements."""


class Implementation(_Model):
    objects: tuple[ImplementationObject, ...] = ()


# ---------------------------------------------------------------- the spec


class Spec(_Model):
    schema_version: Literal[1]
    spec_version: Annotated[int, Field(ge=1)]
    client: KeelId
    requirements: Requirements
    provenance: dict[KeelId, Provenance] = Field(default_factory=dict[KeelId, Provenance])
    open_questions: tuple[OpenQuestion, ...] = ()
    implementation: Implementation = Implementation()

    @model_validator(mode="after")
    def _cross_layer(self) -> Spec:
        ids = self.requirements.ids()
        errors: list[str] = []
        if missing := sorted(set(ids) - set(self.provenance) - {ORGANIZATION_ID}):  # organization: optional
            errors.append(f"requirements without provenance: {', '.join(missing)}")
        if unknown := sorted(set(self.provenance) - set(ids)):
            errors.append(f"provenance for unknown requirement ids: {', '.join(unknown)}")
        for q in self.open_questions:
            if bad := sorted(q.about - set(ids)):
                errors.append(f"open question {q.id} is about unknown ids: {', '.join(bad)}")
        for n, qid in _duplicates(q.id for q in self.open_questions):
            errors.append(f"open question id {qid!r} is used {n} times")
        for n, kid in _duplicates(o.keel_id for o in self.implementation.objects):
            errors.append(f"implementation keel_id {kid!r} is used {n} times")
        for o in self.implementation.objects:
            if bad := sorted(o.realises - set(ids)):
                errors.append(f"implementation {o.keel_id} realises unknown requirement ids: {', '.join(bad)}")
        if errors:
            raise ValueError("; ".join(errors))
        return self
