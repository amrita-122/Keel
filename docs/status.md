# Status

Updated: 2026-12-06 (session 4)

**Current phase:** Phase 2 (brief stage 2: config engine), **approved 2026-12-02**, steps 2.1–2.3 and the generic part of 2.4a done. Branch `stage-2-config`.
Plan and acceptance criteria: [phase-1.md § Phase 2 proposal](phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine) ·
per-task results: [tasks.md](tasks.md) · stage-1 answers: [stage1-findings.md](stage1-findings.md).

## Built and verified
- Phase 1 complete ([phase-1.md](phase-reports/phase-1.md)). Live bench `harrison.localhost:8080`, scratch bench 127.0.0.1:8081 (no egress).
- Step 2.1: uv workspace (`keel_spec`, `keel_erpnext`, `keel_config`), ruff, pyright (strict), pre-commit. Keel Postgres: `compose/keel.sh up -d`.
- Step 2.2 `keel_spec`: models, strict YAML loader, requirements and plan hashes. Format: [spec-format.md](spec-format.md).
- Step 2.3 `keel_erpnext`: scratch-only client, compare-and-set + read-back. Integration 6 passed (run by Amrita).
- Step 2.4a (generic): `keel_config/plan.py`, read-only diff over natural keys, plan hash, refusals. `uv run pytest` → 114 passed; ruff, pyright clean (`885a6a2`).
- Claude may now run `uv run pytest -m integration` (commit `31f4da0`).

## Waiting on Amrita
- **Start Docker Desktop** (and the scratch bench) so 2.4a can probe ERPNext field names on scratch.
- M5a: write the case-001 requirements spec in YAML ([spec-format.md](spec-format.md)). Needed for step 2.7.
- Review the case-001 documents. M2a: FY 2027 before 2026-12-31. M4, M5, M7, M8 before Phase 4.

## Next tasks
1. 2.4a mapping: probe Fiscal Year, Account, Cost Center, Budget fields and budget dept + fund on scratch, then map and add the `diff` CLI.
2. 2.4b: roles and permissions, workflow, stage-1 plan rules.

## Risks
- ~2.4 GiB idle of 12.89 GiB plus Keel Postgres. Rollback does not undo DocType DDL. `.env` files are only on this Mac.
- `stage-1-erpnext` is not merged into `main`; `stage-2-config` builds on it.
- If ERPNext cannot check a budget against department and fund together, M5a budgets need one of the two.
