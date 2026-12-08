# Tasks: Phase 2 (brief stage 2: config engine)

**Status: approved 2026-12-02, in progress.** Branch `stage-2-config` (made from `stage-1-erpnext`, which is not merged
into `main`). The proposal and acceptance criteria are in
[phase-1.md](phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine). Phase 1's task list is in Git
history and summarised in that report. This file covers the current phase only. Update it after each task with
actual results.

Decisions at approval (2026-12-02): 1 = (a) Amrita writes the case-001 requirements spec; 2 = YAML; 3 = Alembic;
4 = pydantic-settings ([ADR 0009](adr/0009-phase-2-dependencies-and-spec-format.md)). Decision 5 (how live gets the
aligned Harrison) is taken at the end of the phase. 2026-12-06: 2.4 split into 2.4a / 2.4b; the plan always uses the
implementation generated from requirements; a budget ERPNext cannot check for both department and fund → refused + open question. 2026-12-07: 2.5 split into 2.5a / 2.5b; approve command, managed-field snapshots, SQLite unit + Postgres integration (ADR 0010).

Legend: **[MANUAL – Amrita]** = you do it by hand. **[MANUAL – never generated]** = you write it, and Claude never
drafts, edits or suggests its content (workflow.md). Unmarked = Claude, inside the approved plan.
Phase 2 never writes to live. The engine targets scratch sites only.

## Steps
| id | Task | Status |
|---|---|---|
| 2.1 | Groundwork: uv workspace (`keel_spec`, `keel_erpnext`, `keel_config`), pins checked on PyPI, ruff / pyright (strict) / pre-commit, Keel Postgres in `compose/keel/`, ADR 0008 (D-05) and ADR 0009 (dependencies) | done 2026-12-02: `uv run pytest` 3 passed; ruff check and format clean; pyright 0 errors; pre-commit hooks pass. Postgres 17.12 + pgvector 0.8.7 healthy on 127.0.0.1:5433; wrong password refused from the Mac |
| 2.2 | `keel_spec`: requirements layer, implementation layer, provenance, versions, canonical JSON, requirements hash and plan hash; YAML `safe_load` only | done 2026-12-02: `uv run pytest` 56 passed (52 spec + 4 CLI); ruff, format, pyright clean. Format reference [spec-format.md](spec-format.md); `python -m keel_spec check <file>`. Bug found by a test and fixed: `18000` vs `18000.00` hashed differently, money now stored with exactly 2 decimals |
| 2.3 | `keel_erpnext`: httpx client, typed errors, read-only retries, `modified` on every write plus read-back, scratch-only guard, refuses `User Permission` writes (ADR 0008) | done 2026-12-02: `uv run pytest` → 105 passed (49 new, fake ERPNext). `uv run pytest -m integration` (run by Amrita) → 6 passed on scratch-test.localhost: versions, stale `modified` → Conflict with nothing overwritten, delete compare-and-set, NotFound/ValidationFailed, child-table read-back, REST list default of 20 rows and full paging. Limit: the child-table test accepts either outcome (rows written, or ReadBackMismatch), so it does not record which one ERPNext chose. Integration tests read the scratch admin password from `compose/scratch/.env`; opt-in with `-m integration` |
| 2.4a | `keel_config` plan and read-only diff, generic part: natural-key lookup as the per-site id map, create / update / none, before-values and `modified`, AmbiguousMatch, site-independent plan hash, generated implementation layer (a written block must match) | done 2026-12-06 (`885a6a2`): `uv run pytest` → 114 passed (9 new, in-memory site); ruff, format, pyright clean |
| 2.4a-map | ERPNext mapping (`keel_erpnext/mapping.py`) for company, fiscal year, accounts, cost centres, Fund doctype + dimension + records, budgets, in dependency order; unmapped requirements block the plan; `python -m keel_config diff` CLI; settings via pydantic-settings | done 2026-12-06: field names read from scratch DocType metadata and naming observed on a clone (Account, Cost Center, Fiscal Year, chart roots). Probe **P23** (fresh clone): one Budget cannot check department and fund together → such budgets refused. `uv run pytest` → 133 passed; `uv run pytest -m integration` → 7 passed (new: diff sends GET only); ruff, format, pyright clean. Manual CLI runs: spec of existing Harrison objects on the clone → 9 × none (budget found as revised `BUDGET-00000007`); amount and monthly action changed → 1 update with 4 fields; `--site harrison.localhost` → TargetRefused, exit 1. Department and fund codes are not written to ERPNext (Claude's choice, see spec-format.md) |
| 2.4b | Roles and permissions, workflow from approval rules, Track Changes, stage-1 plan rules R1–R4 (`keel_erpnext/rules.py`), reader with standard-permission fallback (`keel_erpnext/reader.py`) | done 2026-12-07: field names from scratch DocType metadata; Frappe 16.55.1 source read: custom permission rows replace all standard rows once one exists (`model/meta.py:637-650`), so 2.5 must write permissions through `permission_manager.add/update` (`permissions.py:695` copies standard rows first). `uv run pytest` → 153 passed; `-m integration` → 8 passed (new: standard-permission fallback on scratch); ruff, format, pyright clean. Manual diff of a Harrison-roles spec on the clone: 37 items, states unchanged, transitions differ (`< 5000` vs `<= 4999.99`), narrowing of standard rights the spec does not list. Not proven yet: `net_total` routing (needs a scenario, 2.6) |
| 2.5a | Keel Postgres schema (Alembic `0001`: approvals, runs, operations, id_map), `approve` / `plan` / `apply` / `status` / `db upgrade` CLI, apply with compare-and-set, idempotency keys, crash-resume, lease, requirements-hash + approval check ([ADR 0010](adr/0010-phase-2-apply-approval-and-operations-log.md)) | done 2026-12-07: `uv run pytest` → 168 passed (15 new: conflict, crash after write, lost response, connection refused, lease, unapproved, changed requirements, log contents, approve confirmation); `uv run pytest -m integration` → 11 passed (3 new on scratch + Postgres in a throwaway database: second run zero writes by Version count, another session's edit → 417 and needs_human with nothing overwritten, crash mid-apply → created once); ruff, format, pyright clean. `db upgrade` run on Keel Postgres |
| 2.5b | Permissions only through the permission manager (`add` / `update`; `remove` only to undo a row Keel added; raw Custom DocPerm writes refused); `revise_budget` (revise → update draft → submit, resumable); DocType create (logged, not undoable); Workflow child rows keep unmanaged columns; `undo <run id>` with undo_conflict; budget amounts sent as numbers ([ADR 0011](adr/0011-phase-2-permission-writes-revise-and-undo.md)) | done 2026-12-07: `uv run pytest` → 184 passed (16 new); `uv run pytest -m integration` → 16 passed (5 new: undo update+create and older-run undo_conflict, undo_conflict on another session's edit, permission write keeps the standard rows then undo, DocType create not undoable, revise_budget on `harrison-probe.localhost`); ruff, pyright clean. Found on scratch: string budget amounts → HTTP 500 (2.4 mapping bug, fixed); a Role with a permission row cannot be deleted. Limits in ADR 0011 |
| 2.6 | Empty-site build: `setup_complete`, full spec, second run all "none", conflicting edit → needs_human | todo |
| 2.7 | Case-001 Harrison on scratch from Amrita's spec (needs M5a), then re-plant $5,000 (D-17) | todo |
| 2.8 | Phase 2 report and Phase 3 proposal | todo |

## Manual tasks for Amrita
| id | Task | Who | Status |
|---|---|---|---|
| M5a | Write the case-001 requirements spec in YAML once 2.2 fixes the schema. It is the input to 2.7 and doubles as M5 gold requirements | **[MANUAL – never generated]** | **ready to start** (2.2 done; format in [spec-format.md](spec-format.md)) |
| R1 | Review the case-001 documents (`bench/cases/001/`, written by Claude, ADR 0007) | **[MANUAL – Amrita]** | todo |
| M2a | Create fiscal year 2027 before any scenario or probe needs dates after 2026-12-31 | **[MANUAL – Amrita]** in the UI, logged in the config log | todo, due 2026-12-31 |
| M4 | Acceptance examples for case 001 (brief §6) | **[MANUAL – never generated]** | todo (before Phase 4) |
| M5 | Gold outcomes for case 001 (gold requirements = M5a) | **[MANUAL – never generated]** | todo (before Phase 4) |
| M7 | 2–4 variant document sets (`bench/cases/002…`) | **[MANUAL – never generated]** | todo (before Phase 4) |
| M8 | Gold requirements for each variant case | **[MANUAL – never generated]** | todo (before Phase 4) |
