# Status

Updated: 2026-12-07 (session 5)

**Current phase:** Phase 2 (brief stage 2: config engine), **approved 2026-12-02**, steps 2.1–2.6 done. Branch `stage-2-config`.
Plan and acceptance criteria: [phase-1.md § Phase 2 proposal](phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine) ·
per-task results: [tasks.md](tasks.md) · stage-1 answers: [stage1-findings.md](stage1-findings.md).

## Built and verified
- Phase 1 complete ([phase-1.md](phase-reports/phase-1.md)). Live bench `harrison.localhost:8080`, scratch bench 127.0.0.1:8081 (no egress).
- 2.1–2.3: uv workspace, `keel_spec` (format: [spec-format.md](spec-format.md)), `keel_erpnext` scratch-only client with compare-and-set.
- 2.4a/b: read-only plan/diff, ERPNext mapping, roles, permissions, PO workflow, plan rules R1–R4.
- 2.5a/b: operations log, approve/plan/apply/status/undo CLI, crash-resume, permission manager writes, revise_budget ([ADR 0010](adr/0010-phase-2-apply-approval-and-operations-log.md), [ADR 0011](adr/0011-phase-2-permission-writes-revise-and-undo.md)).
- 2.6: empty-site build ([ADR 0012](adr/0012-empty-site-setup-plan.md)): first plan = setup wizard only, then the rest. Acceptance criteria 1–3 shown on a new empty site; PO `net_total` routing proven. `uv run pytest` → 201 passed; `-m integration` → 23 passed; ruff, format, pyright, pre-commit clean.

## Waiting on Amrita
- **Confirm the new optional spec field `organization.timezone`** (ADR 0012). Needed only to build an empty site.
  It changed every spec's requirements hash once; only test approvals existed.
- M5a: write the case-001 requirements spec (read "What ERPNext can realise" in [spec-format.md](spec-format.md)). Check it with
  `uv run python -m keel_config diff <file> --site scratch-test.localhost` (read-only).
- Review the case-001 documents. M2a: FY 2027 before 2026-12-31. M4, M5, M7, M8 before Phase 4.

## Next tasks
1. 2.7: case-001 Harrison on scratch from Amrita's spec (blocked on M5a), then re-plant $5,000.
2. 2.8: Phase 2 report and Phase 3 proposal.

## Risks
- ~2.4 GiB idle of 12.89 GiB plus Keel Postgres. Rollback does not undo DocType DDL (undo refuses it). Undo the newest run first. `harrison-probe` budgets differ from live. `.env` files are only on this Mac.
- `stage-1-erpnext` is not merged into `main`; `stage-2-config` builds on it. Scratch site `keel-empty.localhost` is kept for inspection (the integration test recreates it).
- Renames are not built. Renaming a department plans a new cost centre. Renaming an account updates its `account_name`, but the ERPNext record name stays the same, so the budgets that refer to it plan a new budget (seen in 2.6). Fix before 2.7 if Amrita's spec renames anything Harrison already has.
