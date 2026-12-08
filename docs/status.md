# Status

Updated: 2026-12-07 (session 5)

**Current phase:** Phase 2 (brief stage 2: config engine), **approved 2026-12-02**, steps 2.1–2.5b done. Branch `stage-2-config`.
Plan and acceptance criteria: [phase-1.md § Phase 2 proposal](phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine) ·
per-task results: [tasks.md](tasks.md) · stage-1 answers: [stage1-findings.md](stage1-findings.md).

## Built and verified
- Phase 1 complete ([phase-1.md](phase-reports/phase-1.md)). Live bench `harrison.localhost:8080`, scratch bench 127.0.0.1:8081 (no egress).
- Step 2.1: uv workspace (`keel_spec`, `keel_erpnext`, `keel_config`), ruff, pyright (strict), pre-commit. Keel Postgres: `compose/keel.sh up -d`.
- Step 2.2 `keel_spec`: models, strict YAML loader, requirements and plan hashes. Format: [spec-format.md](spec-format.md).
- Step 2.3 `keel_erpnext`: scratch-only client, compare-and-set + read-back. Integration 6 passed (run by Amrita).
- Step 2.4a: read-only plan/diff (`keel_config`), ERPNext mapping (`keel_erpnext/mapping.py`), `python -m keel_config diff`. `uv run pytest` → 133 passed; `-m integration` → 7 passed; ruff, pyright clean. Probe P23: a budget cannot check department and fund together.
- Step 2.4b: roles, permissions (effective = custom rows, else standard), PO workflow from approval rules, Track Changes, plan rules R1–R4. `uv run pytest` → 153 passed; `-m integration` → 8 passed; ruff, pyright clean.
- Step 2.5a: operations log in Postgres (Alembic), approve/plan/apply/status CLI, compare-and-set, crash-resume ([ADR 0010](adr/0010-phase-2-apply-approval-and-operations-log.md)). `uv run pytest` → 168 passed; `-m integration` → 11 passed.
- Step 2.5b: permissions via the permission manager, revise_budget, DocType create, undo / undo_conflict ([ADR 0011](adr/0011-phase-2-permission-writes-revise-and-undo.md)). `uv run pytest` → 184 passed; `-m integration` → 16 passed. Fixed: budget amounts sent as strings broke ERPNext validation.

## Waiting on Amrita
- M5a: write the case-001 requirements spec. Read the new "What ERPNext can realise" section of [spec-format.md](spec-format.md) first (no fund on budgets; a role's `may` is complete).
  Check it with `uv run python -m keel_config diff <file> --site scratch-test.localhost` (read-only).
- Review the case-001 documents. M2a: FY 2027 before 2026-12-31. M4, M5, M7, M8 before Phase 4.

## Next tasks
1. 2.6: empty-site build from a spec, second run all none, conflict → needs_human (and the PO net_total routing scenario).

## Risks
- ~2.4 GiB idle of 12.89 GiB plus Keel Postgres. Rollback does not undo DocType DDL (undo refuses it). Undo the newest run first. `harrison-probe` budgets now differ from live (revised by tests). `.env` files are only on this Mac.
- `stage-1-erpnext` is not merged into `main`; `stage-2-config` builds on it.
- Renaming an account or department in the spec plans a create, not a rename; explicit renames are not built yet.
