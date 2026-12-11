"""Keel config engine CLI (scratch sites only in Phase 2).

    python -m keel_config diff <spec.yaml> --site <site>     read-only diff (exit 0 match, 3 changes/blocked)
    python -m keel_config db upgrade                         create / migrate Keel's Postgres schema (Alembic)
    python -m keel_config approve <spec.yaml> [--yes]        record your approval of the spec's requirements hash
    python -m keel_config plan <spec.yaml> --site <site>     diff, then store the plan as a run (prints its id)
    python -m keel_config apply <run id> --spec <spec.yaml>  apply or resume a run (needs an approval)
    python -m keel_config undo <run id> [--yes]              reverse an applied run (refused if any step can't be)
    python -m keel_config status <run id>                    the run and its operations

Exit codes: 0 done; 1 error or refused; 2 usage; 3 diff found changes or blocked items; 4 the run needs a human;
5 a write's outcome is unknown (run `apply` again to resolve it by reading).
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

import sqlalchemy as sa
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from keel_config.apply import ApplyError, OutcomeUnknown, apply_run, approve, save_plan
from keel_config.db import Operation, Run, RunStatus, upgrade
from keel_config.plan import ErpReader, Plan, PlanError, compute_plan, render, resolve_implementation
from keel_config.settings import KeelDbSettings, ScratchSettings
from keel_config.undo import undo_run
from keel_erpnext import ErpClient, ErpError, PasswordAuth, ScratchTarget, scratch
from keel_erpnext.mapping import map_requirements
from keel_spec import SpecLoadError, load_spec, requirements_hash
from keel_spec.models import Spec


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m keel_config")
    sub = parser.add_subparsers(dest="command", required=True)
    diff = sub.add_parser("diff", help="read-only diff of a spec against a scratch site")
    diff.add_argument("spec", type=Path)
    diff.add_argument("--site", required=True, help="scratch site, e.g. scratch-test.localhost")
    db = sub.add_parser("db", help="Keel database")
    db.add_argument("action", choices=["upgrade"])
    ap = sub.add_parser("approve", help="approve a spec's requirements")
    ap.add_argument("spec", type=Path)
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    pl = sub.add_parser("plan", help="diff and store the plan as a run")
    pl.add_argument("spec", type=Path)
    pl.add_argument("--site", required=True)
    apl = sub.add_parser("apply", help="apply or resume a run")
    apl.add_argument("run_id", type=uuid.UUID)
    apl.add_argument("--spec", type=Path, required=True)
    un = sub.add_parser("undo", help="undo an applied run")
    un.add_argument("run_id", type=uuid.UUID)
    un.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    st = sub.add_parser("status", help="show a run")
    st.add_argument("run_id", type=uuid.UUID)
    return parser


def main(argv: list[str], *, ask: Callable[[str], str] = input) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "diff":
            plan, _ = _plan(args.spec, scratch(args.site))
            print(render(plan))
            return 3 if plan.changes or plan.blocked else 0
        if args.command == "db":
            upgrade(_engine())
            print("database schema is at the latest migration")
            return 0
        if args.command == "approve":
            return _approve(args.spec, args.yes, ask)
        if args.command == "plan":
            target = scratch(args.site)
            plan, spec = _plan(args.spec, target)
            print(render(plan))
            run_id = save_plan(_sessions(), plan, spec)
            print(f"\nstored as run {run_id} ({len(plan.changes)} operation(s)); apply with:")
            print(f"  python -m keel_config apply {run_id} --spec {args.spec}")
            return 0
        if args.command == "apply":
            return _apply(args.run_id, args.spec)
        if args.command == "undo":
            return _undo(args.run_id, args.yes, ask)
        return _status(args.run_id)
    except (SpecLoadError, OSError) as e:
        print(f"spec: {e}", file=sys.stderr)
        return 1
    except ValidationError as e:  # settings; pydantic never echoes a SecretStr value
        print(f"settings: {e.error_count()} error(s): " + "; ".join(str(x["msg"]) for x in e.errors()), file=sys.stderr)
        return 1
    except OutcomeUnknown as e:
        print(f"OutcomeUnknown: {e}\nrun `apply` again: it reads the record to decide", file=sys.stderr)
        return 5
    except (ErpError, PlanError, ApplyError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    except SQLAlchemyError as e:  # the message is not printed; only its class
        print(f"database: {type(e).__name__}; is Keel Postgres up (compose/keel.sh up -d) and migrated "
              "(python -m keel_config db upgrade)?", file=sys.stderr)  # fmt: skip
        return 1


def _engine() -> sa.Engine:
    return sa.create_engine(KeelDbSettings().url(), pool_pre_ping=True)  # pyright: ignore[reportCallIssue]


def _sessions() -> sessionmaker[Session]:
    return sessionmaker(_engine(), expire_on_commit=False)


def _client(target: ScratchTarget) -> ErpClient:
    settings = ScratchSettings()  # pyright: ignore[reportCallIssue]
    return ErpClient(target, PasswordAuth(settings.admin_user, settings.admin_password))


def _plan(spec_path: Path, target: ScratchTarget) -> tuple[Plan, Spec]:
    """The target is built (and guarded) by the caller before any spec or credential is read."""
    spec = load_spec(spec_path)
    mapping = map_requirements(spec.requirements)
    objects = resolve_implementation(spec, mapping.objects)
    with _client(target) as client:
        plan = compute_plan(
            objects,
            ErpReader(client),
            site=target.site,
            requirements_hash=requirements_hash(spec),
            unsupported=mapping.unsupported,
            protected_roles=mapping.protected_roles,
            setup=mapping.setup,
            setup_gap=mapping.setup_gap,
        )
    return plan, spec


def _approve(spec_path: Path, yes: bool, ask: Callable[[str], str]) -> int:
    spec = load_spec(spec_path)
    rh = requirements_hash(spec)
    r = spec.requirements
    counts = {
        "fiscal years": len(r.fiscal_years),
        "accounts": len(r.accounts),
        "departments": len(r.departments),
        "funds": len(r.funds),
        "budgets": len(r.budgets),
        "roles": len(r.roles),
        "approval rules": len(r.approval_rules),
    }
    open_q = sum(q.status == "open" for q in spec.open_questions)
    print(f"client {spec.client}, spec_version {spec.spec_version}, {spec.requirements.organization.name}")
    print("requirements: " + ", ".join(f"{n} {k}" for k, n in counts.items()))
    print(f"open questions: {open_q}")
    print(f"requirements hash: {rh}")
    if not yes and ask("Type 'approve' to record your approval: ").strip() != "approve":
        print("not approved")
        return 1
    who = getpass.getuser()
    a = approve(_sessions(), spec, approved_by=who)
    print(f"approved by {a.approved_by} at {a.approved_at.isoformat(timespec='seconds')}")
    return 0


def _apply(run_id: uuid.UUID, spec_path: Path) -> int:
    spec = load_spec(spec_path)
    sessions = _sessions()
    with sessions() as s:
        run = s.get(Run, run_id)
        if run is None:
            print(f"run {run_id} does not exist", file=sys.stderr)
            return 1
        site = run.site
    target = scratch(site)  # the stored site is guarded again before credentials are read
    owner = f"{getpass.getuser()}@cli"
    with _client(target) as client:
        status = apply_run(sessions, run_id, spec=spec, client=client, owner=owner)
    print(f"run {run_id}: {status.value}")
    if status is RunStatus.NEEDS_HUMAN:
        _status(run_id)
        return 4
    return 0


def _undo(run_id: uuid.UUID, yes: bool, ask: Callable[[str], str]) -> int:
    sessions = _sessions()
    with sessions() as s:
        run = s.get(Run, run_id)
        if run is None:
            print(f"run {run_id} does not exist", file=sys.stderr)
            return 1
        site = run.site
    target = scratch(site)  # the stored site is guarded again before credentials are read
    _status(run_id)
    if not yes and ask("Type 'undo' to reverse this run: ").strip() != "undo":
        print("not undone")
        return 1
    with _client(target) as client:
        status = undo_run(sessions, run_id, client=client, owner=f"{getpass.getuser()}@cli")
    print(f"run {run_id}: {status.value}")
    if status is RunStatus.NEEDS_HUMAN:
        _status(run_id)
        return 4
    return 0


def _status(run_id: uuid.UUID) -> int:
    with _sessions()() as s:
        run = s.get(Run, run_id)
        if run is None:
            print(f"run {run_id} does not exist", file=sys.stderr)
            return 1
        print(f"run {run.id} on {run.site}: {run.status.value}" + (f" ({run.reason})" if run.reason else ""))
        print(f"requirements {run.requirements_hash}  plan {run.plan_hash}")
        for op in s.scalars(sa.select(Operation).where(Operation.run_id == run_id).order_by(Operation.step)):
            name = op.erp_name or "(new)"
            err = f"  {op.error}" if op.error else ""
            print(f"{op.step:>3} {op.state.value:<13} {op.action:<6} {op.doctype} {name} [{op.keel_id}]{err}")
        return 4 if run.status is RunStatus.NEEDS_HUMAN else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
