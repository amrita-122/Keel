# 0010: Phase 2 apply: approval record, operations log snapshots, test databases

- Status: accepted
- Date: 2026-12-07
- Approved by: Amrita (chat, 2026-12-07: approve command, managed-fields snapshots, split 2.5a/2.5b, SQLite unit + Postgres integration)
- Brief rows affected: none in §19 (implements §8 "Safe apply and undo" for scratch sites; gate 1 tokens unchanged)
- Source: Phase 2 proposal step 5 ([phase-1.md](../phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine))

## Context
Phase 2 acceptance criterion 5 says apply refuses a spec whose requirements hash differs from the approved one.
Signed approval tokens (brief §7) arrive in Phase 3, so Phase 2 needs a stand-in. The operations log must hold
before- and after-states (brief §8); how much of a record to keep was open.

## Decision
- `python -m keel_config approve <spec>` shows the requirements and their hash, asks the person to type `approve`,
  and stores a row in `approvals` (client, spec_version, requirements hash, OS user name, time). `apply` refuses a
  run unless its spec's requirements hash equals the run's and has an approval row. Phase 3 replaces this with
  signed tokens; the check stays in code.
- Operation snapshots store only the fields Keel manages, plus the record's name and `modified`; child rows keep
  only the columns Keel manages.
- Database code is unit-tested on SQLite in memory with the schema built by the real Alembic migration, and
  integration-tested on Keel Postgres in a throwaway database (`keel_it_<hex>`) that is dropped afterwards.

## Options considered
- Approval: a durable approvals table (chosen) versus an `--approved-hash` flag on apply (simpler, but nothing
  records who approved what).
- Snapshots: managed fields (chosen; enough for undo and compare-and-set, cannot capture unrelated or secret
  fields) versus whole records (more forensic detail, larger, stores unmanaged data).
- Test database: SQLite unit + Postgres integration (chosen; `uv run pytest` needs no services) versus Postgres
  everywhere (exact, but unit tests need Docker).

## Consequences
- The Phase 2 approval is not authenticated: anyone with the Mac account can approve. Acceptable for scratch-only
  Phase 2; not acceptable for live, which Phase 2 cannot reach.
- SQLite and Postgres differ (JSONB, locking); the integration tests cover Postgres.
- Tests: `tests/unit/keel_config/test_apply.py` (approval, changed requirements, conflict, crash, lost response,
  lease, log contents), `test_config_cli.py::test_approve_records_only_after_typed_confirmation`,
  `tests/integration/test_apply_scratch.py`.
