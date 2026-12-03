# 0009: Phase 2 dependencies and spec file format

- Status: accepted
- Date: 2026-12-02
- Approved by: Amrita (chat, 2026-12-02: "approve 1a ill write, 2 YAML, 3 Alembic, 4 pydantic-settings")
- Brief rows affected: none in §19 (the brief allows YAML or JSON specs and leaves migrations and settings open)
- Source: [Phase 2 proposal](../phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine), decisions 2–4

## Context
Phase 2 builds the spec, the ERPNext adapter and the config engine. The approved stack already covers Pydantic v2,
SQLAlchemy 2 with psycopg 3, Postgres with pgvector, httpx, pytest, ruff, pyright, pre-commit and uv. Three choices
were left open: the spec file format, how the database schema evolves, and how settings are loaded and validated.

## Decision
- **Spec files are YAML**, loaded only with PyYAML `yaml.safe_load`. A spec is never loaded with `yaml.load` or any
  loader that can build Python objects. After loading, it is validated by the Pydantic models. The hashes are taken
  over a canonical JSON form, so they do not depend on the YAML layout or comments.
- **Alembic** manages Keel's Postgres schema from the first table (the operations log).
- **pydantic-settings** loads and validates settings from the environment. Secrets are `SecretStr` and are never
  logged.

Pins (each checked on PyPI on 2026-12-02; the full set is in the root `pyproject.toml` and `uv.lock`): pydantic
2.14.4, pydantic-settings 2.16.3, PyYAML 6.0.4, SQLAlchemy 2.1.9, psycopg[binary] 3.3.9, Alembic 1.20.1, httpx 0.28.1,
pytest 9.2.0, ruff 0.17.6, pyright 1.1.414, pre-commit 4.7.0. httpx stays on 0.28.1, the version the stage-1 probes
proved against ERPNext, rather than 0.29.0 (released 2026-11-26). Moving to 0.29.0 is a later, separate change.
Keel's Postgres image: `pgvector/pgvector` 0.8.7-pg17, pinned by digest (the image P18 measured).

## Options considered
- YAML (chosen): Amrita writes the case-001 requirements spec by hand (decision 1a), and YAML allows comments and is
  easier to write. Risk: unsafe loaders. Mitigated by `safe_load` only, with a test. JSON: no dependency, but painful
  to write by hand.
- Alembic (chosen): it keeps a schema history once real runs exist, at the cost of one more tool. `create_all`:
  simpler now, but every later change needs hand-written SQL.
- pydantic-settings (chosen): typed and validated, and maintained by the Pydantic team. Hand-written env parsing:
  no dependency, but more code to test.

## Consequences
- Three new runtime dependencies, all widely used and maintained.
- pyright from PyPI downloads a Node.js runtime on its first run (seen 2026-12-02). It only runs as a dev tool.
- Tests: a spec containing a Python-object YAML tag (`!!python/object`) is rejected (Phase 2 step 2). Settings
  tests check that no secret appears in `repr` or logs (step 5).
