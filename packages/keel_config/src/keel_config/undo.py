"""Undo an applied run on a scratch site (brief §8 "Safe apply and undo"; Phase 2 step 2.5b).

Rules enforced here, in code:
- Undo first checks that every applied operation can be reversed, and refuses the whole undo (nothing written, run
  unchanged) when one cannot: a DocType create (DDL; deleting it would drop its table), a create of a submitted
  document (Keel never deletes posted documents), a `revise_budget` change (the old budget stays cancelled), or a
  Workflow change after which documents sit in states the earlier Workflow did not have.
- Operations are reversed in reverse step order, each with compare-and-set against the `modified` Keel recorded
  after applying it. A record changed since then is not touched: the operation becomes `undo_conflict` and the run
  needs a human.
- Each reversal is logged as `undoing` before it is made; an interrupted undo is resumed by reading the record.
- Only a run whose status is `applied` (or an interrupted `undoing`) can be undone. A run that needs a human is
  decided by a human first.

Permissions: a row Keel added is removed (permission manager `remove`; a Role cannot be deleted while a permission
row names it, LinkExistsError, scratch probe 2026-12-07); a row Keel changed gets its earlier flags back.
Known limit: the doctype keeps its custom permission rows, which are copies of the standard ones, so access is the
same as before, but later ERPNext changes to that doctype's standard permissions no longer apply to it.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Mapping
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy.orm import Session, sessionmaker

from keel_config.apply import (
    PERMISSION,
    ApplyError,
    OutcomeUnknown,
    RunNotResumable,
    claim_lease,
    release_lease,
    renew_lease,
    set_run_status,
)
from keel_config.db import IdMap, Operation, OpState, Run, RunStatus, utcnow
from keel_erpnext import Conflict, ErpClient, ErpError, NotFound, ServerError, Transport, mismatched_fields
from keel_erpnext.mapping import PERM_FLAGS
from keel_erpnext.reader import ErpReader
from keel_erpnext.rules import REVISE_BUDGET, SETUP_WIZARD
from keel_erpnext.writes import (
    NeedsHuman,
    keep_unmanaged_child_columns,
    remove_permission,
    write_permission,
)

_SNAPSHOT_META = ("name", "modified")


class NotReversible(ApplyError):
    """At least one applied operation cannot be reversed; nothing was written."""


def irreversible(op: Operation, reader: ErpReader) -> str | None:
    """Why an applied operation cannot be undone, or None if it can."""
    if op.doctype == "DocType" and op.action == "create":
        return "creating a DocType is DDL; deleting it would drop its table"
    if op.action == "create" and op.desired.get("docstatus") == 1:
        return "it created a submitted document; Keel never deletes posted documents"
    if op.via == REVISE_BUDGET:
        return "revise_budget cancelled the old budget; a cancelled budget cannot be restored"
    if op.via == SETUP_WIZARD:
        return "the setup wizard set up the site (company, chart, fiscal year); drop the scratch site instead"
    if op.action == "update" and op.before is None:
        return "no before-state was recorded"
    if op.doctype == "Workflow" and op.action == "update" and "states" in op.desired and op.before is not None:
        before = {str(r.get("state")) for r in _rows(op.before.get("states"))}
        after = {str(r.get("state")) for r in _rows(op.desired["states"])}
        document_type = op.natural_key.get("document_type")
        if isinstance(document_type, str):
            stranded = [s for s in sorted(after - before) if reader.count(document_type, {"workflow_state": s})]
            if stranded:
                return f"documents are in state(s) the earlier workflow does not have: {', '.join(stranded)}"
    return None


def undo_run(
    sessions: sessionmaker[Session],
    run_id: uuid.UUID,
    *,
    client: ErpClient,
    owner: str,
    now: Callable[[], dt.datetime] = utcnow,
    after_write: Callable[[str], None] | None = None,
) -> RunStatus:
    """Undo (or resume undoing) one run. Returns UNDONE or NEEDS_HUMAN; raises when it cannot start."""
    reader = ErpReader(client)
    with sessions() as s:
        run = s.get(Run, run_id)
        if run is None:
            raise ApplyError(f"run {run_id} does not exist")
        if run.status is RunStatus.UNDONE:
            return RunStatus.UNDONE
        if run.status not in (RunStatus.APPLIED, RunStatus.UNDOING):
            raise RunNotResumable(f"run {run_id} is {run.status.value}; only an applied run can be undone")
        if client.target.site != run.site:
            raise ApplyError(f"run {run_id} is for {run.site}, not {client.target.site}")
        ops = list(s.scalars(sa.select(Operation).where(Operation.run_id == run_id).order_by(Operation.step.desc())))
        for op in ops:
            s.expunge(op)
    blockers = [
        f"{op.keel_id}: {why}" for op in ops if op.state is OpState.APPLIED and (why := irreversible(op, reader))
    ]
    if blockers:
        raise NotReversible("cannot undo this run, nothing was changed: " + "; ".join(blockers[:10]))
    claim_lease(sessions, run_id, owner, now, status=RunStatus.UNDOING)
    try:
        for op in ops:
            if op.state not in (OpState.APPLIED, OpState.UNDOING):
                continue  # planned / failed before writing / already undone
            renew_lease(sessions, run_id, owner, now)
            if not _undo_one(sessions, op, run_id, client, reader, after_write):
                return RunStatus.NEEDS_HUMAN
        set_run_status(sessions, run_id, RunStatus.UNDONE, "")
        return RunStatus.UNDONE
    finally:
        release_lease(sessions, run_id, owner)


def _undo_one(
    sessions: sessionmaker[Session],
    op: Operation,
    run_id: uuid.UUID,
    client: ErpClient,
    reader: ErpReader,
    after_write: Callable[[str], None] | None,
) -> bool:
    resuming = op.state is OpState.UNDOING
    if resuming and op.doctype != PERMISSION:
        decision = _resolve_undo(op, client)
        if decision == "done":
            _mark(sessions, op, run_id, OpState.UNDONE, "recovered after an interrupted undo")
            return True
        if decision != "redo":
            return _conflict(sessions, op, run_id, decision)
    with sessions.begin() as s:  # durable intent BEFORE the write
        row = s.get_one(Operation, op.id)
        row.state = OpState.UNDOING
        row.attempts += 1
    try:
        _reverse(op, client, reader, resuming=resuming)
    except (Transport, ServerError) as e:
        raise OutcomeUnknown(f"undo {op.keel_id}: {e}") from None
    except Conflict as e:
        return _conflict(sessions, op, run_id, str(e))
    except (NeedsHuman, ErpError) as e:
        return _conflict(sessions, op, run_id, f"{type(e).__name__}: {e}")
    if after_write is not None:
        after_write(op.keel_id)
    _mark(sessions, op, run_id, OpState.UNDONE, "recovered after an interrupted undo" if resuming else "")
    return True


def _reverse(op: Operation, client: ErpClient, reader: ErpReader, *, resuming: bool) -> None:
    assert op.erp_name is not None and op.after is not None
    if op.doctype == PERMISSION and op.action == "create":
        added = None if resuming else (op.erp_name, op.modified_after)
        remove_permission(client, reader, op.natural_key, expected=added)
        return
    if op.doctype == PERMISSION:
        assert op.before is not None
        flags = {k: v for k, v in op.before.items() if k in PERM_FLAGS}
        expected = None if resuming else (op.erp_name, op.modified_after)
        write_permission(client, reader, op.natural_key, flags, expected=expected)
        return
    assert op.modified_after is not None
    if op.action == "create":
        client.delete(op.doctype, op.erp_name, expected_modified=op.modified_after)
        return
    restore = _before_values(op)
    current = client.get_doc(op.doctype, op.erp_name)
    restore = keep_unmanaged_child_columns(op.doctype, restore, current)
    client.update(op.doctype, op.erp_name, restore, expected_modified=op.modified_after)


def _resolve_undo(op: Operation, client: ErpClient) -> str:
    """For a record undo left in `undoing`: "done" if the reversal landed, "redo" if the record is as apply left it,
    else the reason a human must decide."""
    assert op.erp_name is not None
    try:
        stored = client.get_doc(op.doctype, op.erp_name)
    except NotFound:
        return "done" if op.action == "create" else "the record no longer exists"
    except ErpError as e:
        raise OutcomeUnknown(f"undo {op.keel_id}: cannot read back after an interrupted undo: {e}") from None
    if op.action == "update" and not list(mismatched_fields(_before_values(op), stored)):
        return "done"
    if str(stored.get("modified")) == str(op.modified_after):
        return "redo"
    return "after an interrupted undo the record differs from both states (someone else changed it)"


def _before_values(op: Operation) -> dict[str, Any]:
    assert op.before is not None
    return {k: v for k, v in op.before.items() if k not in _SNAPSHOT_META}


def _mark(sessions: sessionmaker[Session], op: Operation, run_id: uuid.UUID, state: OpState, note: str) -> None:
    with sessions.begin() as s:
        row = s.get_one(Operation, op.id)
        run = s.get_one(Run, run_id)
        row.state = state
        row.error = note
        if state is OpState.UNDONE and op.action == "create":
            mapped = s.get(IdMap, (run.site, op.keel_id))
            if mapped is not None and mapped.erp_name == op.erp_name:
                s.delete(mapped)


def _conflict(sessions: sessionmaker[Session], op: Operation, run_id: uuid.UUID, reason: str) -> bool:
    _mark(sessions, op, run_id, OpState.UNDO_CONFLICT, f"undo_conflict: {reason}"[:2000])
    set_run_status(sessions, run_id, RunStatus.NEEDS_HUMAN, f"undo step {op.step} {op.keel_id}: {reason}"[:2000])
    return False


def _rows(value: Any) -> list[Mapping[str, Any]]:
    return [cast(Mapping[str, Any], r) for r in cast(list[Any], value)] if isinstance(value, list) else []
