# Status

Updated: 2026-12-02 (session 3)

**Current phase:** Phase 2 (brief stage 2: config engine), **approved 2026-12-02**, steps 2.1–2.2 done, 2.3 implemented (integration tests not run yet). Branch `stage-2-config`.
Plan and acceptance criteria: [phase-1.md § Phase 2 proposal](phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine) ·
per-task results: [tasks.md](tasks.md) · stage-1 answers: [stage1-findings.md](stage1-findings.md).

## Built and verified
- Phase 1 complete ([phase-1.md](phase-reports/phase-1.md)). Live bench `harrison.localhost:8080`, scratch bench 127.0.0.1:8081 (no egress).
- Step 2.1: root uv workspace with `keel_spec`, `keel_erpnext`, `keel_config` (empty packages). `uv run pytest` → 3 passed;
  `uv run ruff check .` and `ruff format --check .` clean; `uv run pyright` (strict) → 0 errors; pre-commit installed, all hooks pass.
- Keel Postgres: `compose/keel.sh up -d` → Postgres 17.12 + pgvector 0.8.7, 127.0.0.1:5433, password in `compose/keel/.env` (random, mode 600). Wrong password refused.
- Step 2.2 `keel_spec`: models, strict YAML loader (duplicate keys and Python tags rejected), requirements and plan hashes,
  `uv run python -m keel_spec check <file>`. `uv run pytest` → 56 passed; ruff, format, pyright (strict) clean. Format: [spec-format.md](spec-format.md).
- Step 2.3 `keel_erpnext`: scratch-only target, typed errors, compare-and-set + read-back, bounded read retries, method allowlists,
  User/User Permission writes and posted-document deletes refused. `uv run pytest` → 105 passed. Integration (`-m integration`): written, **not run**.
- ADR 0008 (D-05: User Permissions read and reported, never written; `user` is a required field in Frappe 16.55.1).
  ADR 0009 (YAML via `safe_load`, Alembic, pydantic-settings; pins).

## Waiting on Amrita
- **Decide how integration tests get the scratch password** (see session notes / chat).
- M5a: write the case-001 requirements spec in YAML ([spec-format.md](spec-format.md)); can start now. Needed for step 2.7.
- Review the case-001 documents. M2a: FY 2027 before 2026-12-31. M4, M5, M7, M8 before Phase 4.

## Next tasks
1. Run the 2.3 integration tests once Amrita decides the credential question.
2. Step 2.4 plan and read-only diff.

## Risks
- ~2.4 GiB idle of 12.89 GiB plus Keel Postgres. Rollback does not undo DocType DDL. `.env` files are only on this Mac.
- `stage-1-erpnext` is not merged into `main`; `stage-2-config` builds on it.
