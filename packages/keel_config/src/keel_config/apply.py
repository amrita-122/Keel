"""Approve, store a plan, and apply it to a scratch site (brief §8 "Safe apply and undo"; Phase 2 step 2.5a).

Rules enforced here, in code:
- Apply refuses a spec whose requirements hash differs from the run's, or has no approval (Phase 2 stand-in for
  gate 1, approved 2026-12-07). It is checked before the first write of every apply call.
- Every write has an operations-log row with an idempotency key, committed in state `applying` BEFORE the write, so
  a crash at any point leaves a durable record of what may have happened.
- Updates are compare-and-set on `modified` (ERPNext rejects a stale value: stage-1 rows 3, 17). A create first
  checks that nothing matching the natural key appeared since the plan. A conflict fails the operation, nothing is
  overwritten, and the run goes to needs_human.
- A write whose outcome is unknown (transport error, HTTP 5xx) leaves the operation in `applying`. The next apply
  resolves it by reading the record: already as desired → applied; untouched → written again; changed by someone
  else → needs_human. An operation marked `applied` is never written again.
- A run is applied by one process at a time (a lease on the run row).
- Snapshots hold only the managed fields plus name and `modified` (approved 2026-12-07).

Not in this step (2.5b): permission writes through Frappe's permission manager, `revise_budget`, DocType creation,
deletes and undo. A plan containing any of them is refused before the first write.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Mapping
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy.orm import Session, sessionmaker

from keel_config.db import Approval, IdMap, Operation, OpState, Run, RunStatus, utcnow
from keel_config.plan import Action, Plan
from keel_erpnext import (
    AlreadyExists,
    Conflict,
    ErpClient,
    ErpError,
    ServerError,
    Transport,
    mismatched_fields,
)
from keel_erpnext.reader import ErpReader
from keel_spec import requirements_hash
from keel_spec.hashing import sha256
from keel_spec.models import Spec

LEASE = dt.timedelta(minutes=10)
NOT_YET = ("Custom DocPerm", "DocType")  # 2.5b


class ApplyError(Exception):
    """Base: apply did not run or stopped. Nothing is reported as success."""


class NotApproved(ApplyError):
    pass


class RequirementsChanged(ApplyError):
    pass


class PlanRefused(ApplyError):
    pass


class RunBusy(ApplyError):
    pass


class RunNotResumable(ApplyError):
    pass


class UnsupportedOperation(ApplyError):
    pass


class OutcomeUnknown(ApplyError):
    """A write got no clear answer. Its operation stays `applying`; run apply again to resolve it by reading."""


# ---------------------------------------------------------------- approvals and plans


def approve(sessions: sessionmaker[Session], spec: Spec, *, approved_by: str) -> Approval:
    with sessions.begin() as s:
        a = Approval(
            client=spec.client,
            spec_version=spec.spec_version,
            requirements_hash=requirements_hash(spec),
            approved_by=approved_by,
        )
        s.add(a)
        s.flush()
        s.expunge(a)
        return a


def is_approved(s: Session, rh: str) -> bool:
    found = s.scalar(sa.select(Approval.id).where(Approval.requirements_hash == rh).limit(1))
    return found is not None


def save_plan(sessions: sessionmaker[Session], plan: Plan, spec: Spec) -> uuid.UUID:
    """Store a plan as a run with one planned operation per change. A blocked plan is never stored."""
    if plan.blocked:
        raise PlanRefused("the plan is blocked; answer the blocking items first")
    if plan.requirements_hash != requirements_hash(spec):
        raise PlanRefused("the plan was made from a different spec")
    with sessions.begin() as s:
        run = Run(
            site=plan.site,
            client=spec.client,
            spec_version=spec.spec_version,
            requirements_hash=plan.requirements_hash,
            plan_hash=plan.plan_hash,
            status=RunStatus.PLANNED,
        )
        s.add(run)
        s.flush()
        for item in plan.changes:
            s.add(
                Operation(
                    run_id=run.id,
                    step=item.step,
                    idempotency_key=sha256({"run": str(run.id), "keel_id": item.keel_id}),
                    keel_id=item.keel_id,
                    doctype=item.doctype,
                    action=item.action.value,
                    via=item.via,
                    erp_name=item.name,
                    natural_key=dict(item.natural_key),
                    desired=dict(item.desired),
                    before=None
                    if item.action is Action.CREATE
                    else snapshot(item.desired, item.before, item.name, item.expected_modified),
                    expected_modified=item.expected_modified,
                    state=OpState.PLANNED,
                )
            )
        return run.id


def snapshot(desired: Mapping[str, Any], stored: Mapping[str, Any], name: str | None, modified: Any) -> dict[str, Any]:
    """Managed fields only, plus name and modified. Child rows keep only the columns Keel manages."""
    out: dict[str, Any] = {"name": name, "modified": None if modified is None else str(modified)}
    for key, want in desired.items():
        have = stored.get(key)
        if isinstance(want, list) and isinstance(have, list):
            cols = {k for row in cast(list[Any], want) if isinstance(row, dict) for k in cast(dict[str, Any], row)}
            have = [
                {k: cast(dict[str, Any], r).get(k) for k in sorted(cols)} if isinstance(r, dict) else r
                for r in cast(list[Any], have)
            ]
        out[key] = have
    return out


# ---------------------------------------------------------------- apply


def apply_run(
    sessions: sessionmaker[Session],
    run_id: uuid.UUID,
    *,
    spec: Spec,
    client: ErpClient,
    owner: str,
    now: Callable[[], dt.datetime] = utcnow,
    after_write: Callable[[str], None] | None = None,
) -> RunStatus:
    """Apply (or resume) one run. Returns the final status; raises ApplyError when it cannot proceed.
    `after_write` is a test hook called after each ERPNext write and before the log records it (crash injection)."""
    with sessions.begin() as s:
        run = s.get(Run, run_id)
        if run is None:
            raise ApplyError(f"run {run_id} does not exist")
        if run.status is RunStatus.APPLIED:
            return RunStatus.APPLIED
        if run.status is RunStatus.NEEDS_HUMAN:
            raise RunNotResumable(f"run {run_id} needs a human: {run.reason}")
        if client.target.site != run.site:
            raise ApplyError(f"run {run_id} is for {run.site}, not {client.target.site}")
        rh = requirements_hash(spec)
        if rh != run.requirements_hash:
            raise RequirementsChanged("the spec's requirements changed since this run was planned; plan again")
        if not is_approved(s, rh):
            raise NotApproved(f"requirements hash {rh} has no approval; run `python -m keel_config approve` first")
        later = s.scalars(
            sa.select(Operation.keel_id).where(
                Operation.run_id == run_id,
                sa.or_(Operation.doctype.in_(NOT_YET), Operation.via.is_not(None), Operation.action == "delete"),
            )
        ).all()
        if later:
            raise UnsupportedOperation(
                "this build cannot apply permissions, revise_budget, DocType creation or deletes yet (step 2.5b): "
                + ", ".join(sorted(later)[:10])
            )
    _claim(sessions, run_id, owner, now)
    reader = ErpReader(client)
    try:
        with sessions() as s:
            ids = s.scalars(sa.select(Operation.id).where(Operation.run_id == run_id).order_by(Operation.step)).all()
        for op_id in ids:
            _renew(sessions, run_id, owner, now)
            if not _apply_one(sessions, op_id, run_id, client, reader, after_write):
                return RunStatus.NEEDS_HUMAN
        _set_run(sessions, run_id, RunStatus.APPLIED, "")
        return RunStatus.APPLIED
    finally:
        _release(sessions, run_id, owner)


def _apply_one(
    sessions: sessionmaker[Session],
    op_id: uuid.UUID,
    run_id: uuid.UUID,
    client: ErpClient,
    reader: ErpReader,
    after_write: Callable[[str], None] | None,
) -> bool:
    """True when the operation is applied; False when it failed and the run went to needs_human."""
    with sessions() as s:
        op = s.get_one(Operation, op_id)
        s.expunge(op)
    if op.state is OpState.APPLIED:
        return True
    if op.state is not OpState.PLANNED and op.state is not OpState.APPLYING:
        return _fail(sessions, op, run_id, f"operation is {op.state.value}")
    if op.state is OpState.APPLYING:
        decision = _resolve(op, client, reader)
        if isinstance(decision, dict):
            _mark_applied(sessions, op, run_id, decision, recovered=True)
            return True
        if decision is not None:
            return _fail(sessions, op, run_id, decision)
    with sessions.begin() as s:  # durable intent BEFORE the write
        row = s.get_one(Operation, op_id)
        row.state = OpState.APPLYING
        row.attempts += 1
    try:
        if op.action == "create":
            if names := reader.find(op.doctype, op.natural_key):
                return _fail(sessions, op, run_id, f"conflict: {op.doctype} {names[0]!r} appeared since the plan")
            stored = client.insert(op.doctype, op.desired)
        else:
            assert op.erp_name is not None and op.expected_modified is not None
            stored = client.update(op.doctype, op.erp_name, op.desired, expected_modified=op.expected_modified)
    except (Transport, ServerError) as e:
        raise OutcomeUnknown(f"{op.keel_id}: {e}") from None
    except (Conflict, AlreadyExists) as e:
        return _fail(sessions, op, run_id, f"conflict: {e}")
    except ErpError as e:
        return _fail(sessions, op, run_id, f"{type(e).__name__}: {e}")
    if after_write is not None:
        after_write(op.keel_id)
    _mark_applied(sessions, op, run_id, stored, recovered=False)
    return True


def _resolve(op: Operation, client: ErpClient, reader: ErpReader) -> dict[str, Any] | str | None:
    """For an operation left in `applying`: the stored record if the write landed, an error text if a human must
    decide, or None if nothing was written and the write can be made again."""
    try:
        if op.action == "create":
            names = reader.find(op.doctype, op.natural_key)
            if not names:
                return None
            if len(names) > 1:
                return f"after an interrupted create, {len(names)} records match the natural key"
            stored = dict(reader.get(op.doctype, names[0]))
        else:
            assert op.erp_name is not None
            stored = client.get_doc(op.doctype, op.erp_name)
    except ErpError as e:
        raise OutcomeUnknown(f"{op.keel_id}: cannot read back after an interrupted write: {e}") from None
    if not list(mismatched_fields(op.desired, stored)):
        return stored
    if op.action == "update" and stored.get("modified") == op.expected_modified:
        return None
    return (
        "after an interrupted write the record differs from both the plan and the before-state "
        "(someone else changed it)"
    )


def _mark_applied(
    sessions: sessionmaker[Session], op: Operation, run_id: uuid.UUID, stored: Mapping[str, Any], *, recovered: bool
) -> None:
    name = str(stored.get("name") or op.erp_name)
    with sessions.begin() as s:
        row = s.get_one(Operation, op.id)
        run = s.get_one(Run, run_id)
        row.state = OpState.APPLIED
        row.erp_name = name
        row.after = snapshot(op.desired, stored, name, stored.get("modified"))
        row.modified_after = None if stored.get("modified") is None else str(stored.get("modified"))
        row.error = "recovered after an interrupted write" if recovered else ""
        s.merge(IdMap(site=run.site, keel_id=op.keel_id, doctype=op.doctype, erp_name=name))


def _fail(sessions: sessionmaker[Session], op: Operation, run_id: uuid.UUID, reason: str) -> bool:
    with sessions.begin() as s:
        row = s.get_one(Operation, op.id)
        row.state = OpState.FAILED
        row.error = reason[:2000]
    _set_run(sessions, run_id, RunStatus.NEEDS_HUMAN, f"step {op.step} {op.keel_id}: {reason}"[:2000])
    return False


def _set_run(sessions: sessionmaker[Session], run_id: uuid.UUID, status: RunStatus, reason: str) -> None:
    with sessions.begin() as s:
        run = s.get_one(Run, run_id)
        run.status = status
        run.reason = reason


def _claim(sessions: sessionmaker[Session], run_id: uuid.UUID, owner: str, now: Callable[[], dt.datetime]) -> None:
    t = now()
    with sessions.begin() as s:
        result = s.execute(
            sa.update(Run)
            .where(
                Run.id == run_id,
                sa.or_(Run.lease_until.is_(None), Run.lease_until < t, Run.lease_owner == owner),
            )
            .values(lease_owner=owner, lease_until=t + LEASE, status=RunStatus.APPLYING)
        )
        if cast(sa.CursorResult[Any], result).rowcount != 1:
            raise RunBusy(f"run {run_id} is being applied by another process")


def _renew(sessions: sessionmaker[Session], run_id: uuid.UUID, owner: str, now: Callable[[], dt.datetime]) -> None:
    with sessions.begin() as s:
        result = s.execute(
            sa.update(Run).where(Run.id == run_id, Run.lease_owner == owner).values(lease_until=now() + LEASE)
        )
        if cast(sa.CursorResult[Any], result).rowcount != 1:
            raise RunBusy(f"run {run_id}: lease lost")


def _release(sessions: sessionmaker[Session], run_id: uuid.UUID, owner: str) -> None:
    with sessions.begin() as s:
        mine = sa.update(Run).where(Run.id == run_id, Run.lease_owner == owner)
        s.execute(mine.values(lease_owner=None, lease_until=None))
