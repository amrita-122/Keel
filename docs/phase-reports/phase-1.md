# Phase 1 report: ERPNext v16 by hand, prove the use case (brief stage 1)

Branch `stage-1-erpnext`, 20 commits ahead of `main` (from `8d111e0` to `3984d26`). Written 2026-11-30.
Environment: ERPNext 16.53.0 · Frappe 16.55.1 · frappe_docker v4.2.0 · native arm64 on Apple M5 · Docker 12.89 GiB.
Answers and evidence: [stage1-findings.md](../stage1-findings.md). Live config: [stage1-harrison-config-log.md](../stage1-harrison-config-log.md).

## Verdict
**Go, with conditions.** ERPNext v16 supports the Harrison rules Keel manages:
- budgets with Stop at MR, PO and actual expense;
- budgets per fund;
- amount-conditioned approval routing;
- a read-only inspection role without System Manager;
- company setup and cloning over APIs Keel can call.

It does **not** expose all the evidence Keel needs on its own (row 14), and its approval control can be skipped by a
plain submit (row 6). Both were already anticipated in the brief as "detect, cannot prevent" or "report unknown". They
are handled by D-15 (audit checks) and ADR 0006 (`keel_evidence` for the demo). No redesign of the use case is needed.

## What was built
| Part | Where | Purpose |
|---|---|---|
| Live bench | `compose/bench.sh live` → `harrison.localhost:8080` | The "client" site. Written only by Amrita, or by Claude at her explicit request (config log rows 38–43) |
| Scratch bench | `compose/bench.sh scratch` → `127.0.0.1:8081` | Its own MariaDB and Redis on an `internal: true` network; the gateway is the only way in; no egress (T1.7) |
| Clone | `erp/stage1/clone_live_to_scratch.sh <site> [--from-scratch <src>]` | Live backup → scratch site, then hygiene: mail muted, scheduler off, all live passwords and API secrets removed |
| Empty site | `erp/stage1/new_empty_site.sh <site>` | Empty ERPNext site on scratch for the company-setup probe |
| Probes | `erp/stage1/probes/` (pytest, httpx) | 38 tests; a guard refuses any target except loopback:8081 with scratch credentials |
| Config scripts | `erp/stage1/config/` | `m2_finish.py`, `d14_budget_checks.py` (live, approved), `seed_transactions.py` (scratch only), `run_in_site.sh` (live needs `--live-write`) |
| Memory probe | `erp/stage1/measure_peak_memory.py` | P18 |
| Case 001 | `bench/cases/001/` | Budget workbook, approval matrix, policy. Written by Claude at Amrita's request (ADR 0007) |

**How the parts talk:**
- The probes run on the Mac. They reach scratch sites only through the gateway on 127.0.0.1:8081, using the site name
  as the Host header.
- Every pytest run clones live into a fresh `harrison-probe.localhost` first. Live is touched only by `bench backup`
  inside its container (Docker socket).
- Each test edits only the clone and restores what it changed. The workflow restore is checked by reading it back.
- Each test module writes `erp/stage1/evidence/<id>.json` with the versions, the question, the answer and the raw
  observations.

## Key decisions this phase
- **D-14 (B):** live budgets were revised with ERPNext's own `revise_budget`, turning on the MR and PO checks (row 43).
- **D-15 (B):** self-approval and the direct-submit gap stay on live as real defects for Keel to find. The audit checks
  go into the Phase 2 proposal.
- **D-16 (B) → [ADR 0006](../adr/0006-keel-evidence-built-for-demo.md):** `keel_evidence` is built for the demo and
  also records technical failures.
- **[ADR 0007](../adr/0007-case-001-documents-written-by-claude.md):** Claude wrote the case-001 documents. M4, M5, M7
  and M8 stay Amrita's.
- **D-17 (B):** the Phase 2 config engine builds a Harrison that matches the documents, then $5,000 is re-planted.
- **Open: D-18:** four brief errata.

## Tests run and actual results
Final run, 2026-11-30T04:23Z, from `erp/stage1`:

| Command | Result |
|---|---|
| `uv run pytest -q -ra` | **38 passed** in 66.7 s (before formatting); after `ruff format`, 38 passed in 68.7 s |
| `uv run --with ruff==0.14.7 ruff check .` | All checks passed |
| `uv run --with ruff==0.14.7 ruff format .` | 18 files reformatted (line length 120 set in `pyproject.toml`); formatting-only commit `3984d26` |
| `bash -n` on the three shell scripts | ok |
| `uv run python measure_peak_memory.py` | load 38 passed; idle 2410 MiB, peak 2683 MiB of 12.89 GiB |
| `clone_live_to_scratch.sh big-clone.localhost --from-scratch harrison-big.localhost` (×2) | 17.1 s, 16.5 s; live admin password → 401 on the clone |

Tests per file:
- `test_guard` 8
- `p03` 1
- `p06` 5
- `p07` 2
- `p08` 2
- `p09` 4
- `p10` 5
- `p11` 2
- `p13_p14` 2
- `p17` 3
- `p21` 2
- `p22` 2

**Failures during the phase, all fixed and re-run:**
- P10: the comment count started too early. Test bug.
- P11: I assumed Fund had `allow_rename = 0`. It is 1. My error.
- P21: the role wasn't given User read. Test bug.
- One exploration left the clone's workflow broken. A restore that sent old row ids silently did nothing (now a gotcha);
  the restore helper now sends fresh rows and reads back.

**Not run:** `uv run pyright`. There is no root project yet, and `erp/stage1` has no type-check config. The probes have
type hints, but nothing type-checks them. Keel packages don't exist yet.

## Implemented versus verified
| Item | Status |
|---|---|
| Rows 2–17, 19–22 | Verified by pytest probes or recorded commands and source reads, with evidence files |
| Row 1 (clone time) | Verified up to 3,000 transactions only; larger sites not measured |
| Row 18 (memory) | Measured with a Keel **placeholder**; Keel's real memory is unknown |
| S1 over-budget PO blocked | Verified as a probe (`test_p10_budget.py`) on a clone of live |
| S2 routing below / at / above threshold | Verified as a probe (`test_p09_routing.py`: 3000, 4999.99, 5000, 6000) |
| S3 requester cannot approve own PO | Verified through the workflow; **false** through a plain submit (row 6) |
| S4 planted mismatch observable | Verified: $3,000 is approved by the department head (matrix: Treasurer above $2,500) |
| Scenario isolation from live | Verified by the guard tests; every scenario ran on a fresh clone |

S1–S4 are stage-1 pytest probes, not `keel_scenarios` scenarios. They run on clones of the hand-built site, never on the
site itself (CLAUDE.md: no scenario tests against live).

## Acceptance criteria (session-0-report §8)
1. **"Hand-written scenarios pass on the hand-built site, every checklist item has a recorded answer, the planted
   mismatch is observable": met, with two caveats.** The scenarios pass on clones of the site (by rule). The site is
   partly Claude-built (config log rows 38–43, at Amrita's request), so the README must not call it hand-built. Row 18
   is partial (placeholder).
2. **Each answer cites evidence and versions: met.** Rows 1, 12, 16, 18, 19 and 20 have no version stamp inside their
   evidence; they rely on the environment line of stage1-findings, which covers every answer. Unknowns are stated
   (row 2 validation-error case, row 14 one failure kind, row 21 not exhaustive).
3. **Design-changing findings go to pending-decisions, not applied silently: met.** D-14 to D-18 and ADR 0006. Live
   changes were made only for D-14, after approval.
4. **Report shows exact commands and actual results: met** (above).
5. Gold data is not an exit criterion.

**Deliverables not complete:**
- **M4** (acceptance examples, Amrita) is listed as a Phase 1 deliverable but isn't written. It is first used in
  Slice 1 (Phase 4). Proposal: move it to "before Phase 4", like M5.
- M1 (reading the ERPNext docs) and M2a (FY 2027, due before 2026-12-31) are open.
- M7 is optional until Phase 4.

## What this means for later phases (input to the Phase 2 proposal)
- **Compare-and-set:** always send `modified`. Without it, ERPNext silently loses the other edit (rows 3, 17).
  A 200 reply on a child-table PUT is not proof that it was written (gotcha), so the engine reads back after every write.
- **Plan validation:**
  - never remove a workflow state that documents are in (row 13);
  - never set `allow_self_approval = 0` on the submit transition (row 6);
  - set the fund on PO item rows, not only the header (row 4);
  - budget changes go through `revise_budget`, which gives a new name, so Keel ids map names per site (row 10, §19 #33).
- **Empty-site build** (stage 2 "done when"): `setup_complete` over REST works (row 8).
- **Audit checks (D-15):**
  - self-approved POs;
  - POs submitted without a Workflow comment;
  - approved POs whose total changed later;
  - plus duplicate-invoice and zero-amount settings (row 22).
- **erp-inspect role:** `Auditor` plus Custom DocPerm read rows, set up by the client's admin. Role holders are read
  through Has Role. Claims say "no configuration write path" (row 21).
- **Evidence:** budget-blocked and technical-failure states are "unknown" without `keel_evidence` (row 14, ADR 0006).
  Whether its log row survives Frappe's request rollback must be probed first.
- **Capacity:** about 17 s per clone and about 2.6 GiB peak memory leave room for Postgres and Keel on this Mac
  (rows 1, 18).

## Known limits and debt
- Self-approval and the direct-submit gap are on live by choice (D-15).
- Live structure differs from the case-001 documents (D-17).
- Scratch MariaDB keeps about 700 MiB after sites are dropped. Seen, cause not investigated.
- The probes are stage-1 code: no type checking, and helpers live in `probes/po.py`. They are not a Keel package and
  should not be reused as one.
- `docker stats` sampled only about every 3 s in P18, so short spikes may be missed.
- Row 21 tested 14 whitelisted methods, not all of them.

## Manual actions for Amrita
1. Decide **D-18** (brief errata).
2. Review the case-001 documents in `bench/cases/001/`.
3. Agree to move **M4** to "before Phase 4", or write it now.
4. **M2a:** create fiscal year 2027 in the live UI before 2026-12-31, and log it in the config log.
5. Approve the Phase 2 proposal when it is presented (task C4). Phase 2 does not start without it.

---

## Phase 2 proposal (brief stage 2: config engine)
*Written 2026-11-30. **Approved by Amrita on 2026-12-02:** "approve 1a ill write, 2 YAML, 3 Alembic, 4 pydantic-settings"
(decisions recorded in [ADR 0009](../adr/0009-phase-2-dependencies-and-spec-format.md) and [tasks.md](../tasks.md)).*

**What and why.** Build the deterministic core of Keel, with no LLM:
- the typed spec (`keel_spec`);
- an ERPNext adapter (`keel_erpnext`);
- a config engine (`keel_config`) that maps requirements to ERPNext objects, computes a plan (create / update /
  none / rename / explicit delete), shows the diff read-only, and applies it with compare-and-set writes recorded in
  a durable operations log with stored undo.

Every later stage depends on it. Audit uses the read-only diff, Change uses plan and apply, monitoring uses the diff,
and promotion uses verified plans. Brief §18 stage 2 "done when": *the spec builds an empty site, a second run
changes nothing, and a deliberately conflicting edit is detected, not overwritten.*

**How it fits the architecture.**
- `keel_erpnext` is the only package that knows ERPNext (CLAUDE.md).
- `keel_config` works on Keel ids and typed objects. The operations log and specs live in Keel's Postgres (brief §13).
- In Phase 2 the engine runs as a library and CLI against **scratch sites only**. The MCP tool groups, tokens and
  the admin credential arrive in Phase 3.
- Phase 2 never writes to live. Live stays read-only except `promote_verified_plan`, which is stage 7.

**Approach (small tasks, in this order):**
1. **Groundwork.**
   - Root uv workspace and package skeletons.
   - Exact version pins, each verified against its release page.
   - ruff, pyright and pre-commit; fill in the CLAUDE.md "Commands" section.
   - Postgres + pgvector in `compose/keel/`, bound to loopback.
   - ADR for D-05: Keel reads and reports User Permission records, never writes them.
2. **`keel_spec`.**
   - Pydantic v2 requirements layer: organization, fiscal year, chart of accounts, departments, funds, budgets with
     overrun action, roles, approval rules with self-approval flag.
   - Implementation layer and provenance.
   - `schema_version` / `spec_version`.
   - A canonical JSON form with a **requirements hash** and a plan hash.
   - Unit tests, including "a requirements change changes the hash" and "an implementation change does not".
3. **`keel_erpnext`.**
   - httpx REST client with timeouts and typed errors (`Conflict`, `NotFound`, `PermissionDenied`, `ValidationFailed`,
     `Transport`).
   - Retries only for reads.
   - Every write sends `modified` and is **read back** afterwards (stage-1 rows 3 and 17, and the child-table gotcha).
   - A scratch-only target guard with negative tests, as in stage 1.
4. **`keel_config` plan and diff (read-only).**
   - Natural-key lookup and the per-site Keel id → ERPNext name map (§19 #33; Budget names change on revise).
   - Dependency order: fiscal year → accounts → cost centres → Fund dimension → roles → budgets → workflow →
     Role Permissions and Track Changes on managed doctypes.
   - Plan validation rules from stage 1: never remove a workflow state that documents are in, never set
     `allow_self_approval = 0` on the submit transition, put the fund on item rows, revise budgets through
     `revise_budget`.
5. **Apply, operations log and undo.**
   - Operations table with the states planned / applying / applied / failed / undone / undo_conflict (brief §8).
   - Idempotency key per write; before- and after-snapshots and `modified` stored.
   - Requirements hash checked before every apply.
   - Crash-resume from the log.
   - Undo with compare-and-set.
   - DocType creation (Fund) handled as a non-transactional step (stage-1 DDL gotcha).
   - Never deletes posted documents. Config deletes only as explicit plan items.
6. **Empty-site build.**
   - `setup_complete` over REST for the organization (row 8), then the full spec on a site made by
     `new_empty_site.sh`.
   - Second run = an all-"none" plan with zero writes.
   - A conflicting edit between plan and apply → conflict, nothing overwritten, run goes to needs_human.
7. **Case-001 Harrison (D-17).**
   - Build a Harrison that matches the case-001 documents on a scratch site from the case-001 requirements spec,
     then re-plant $5,000.
   - How live gets that state is decided at the end of the phase (see decisions below).
8. **Phase 2 report** and the Phase 3 proposal.

**Not in Phase 2 (said plainly):**
- The D-15 audit checks (self-approved POs, submits without a Workflow comment, totals raised after approval). They
  are audit logic and go into the stage-4 Audit work, which will use the read-only diff and erp-inspect.
- The fingerprint and preconditions (stage 7 promotion).
- `keel_evidence`. Its rollback probe runs at the start of the phase that builds Investigate (ADR 0006).
- MCP, tokens, LLM calls, the dashboard and CI on GitHub.

**Technologies and alternatives:**
- **Already in the brief stack (no new ADR):** Pydantic v2, SQLAlchemy 2 + psycopg 3, Postgres + pgvector, httpx,
  pytest, ruff, pyright, pre-commit, uv.
- **New dependencies that need your decision:**
  - **pydantic-settings** for the validated settings model the brief requires. It is small and maintained by the
    Pydantic team. The alternative is hand-written env parsing.
  - **PyYAML** (`safe_load` only) if specs are YAML. JSON needs no dependency but is painful to write by hand. The
    brief allows either.
  - **Alembic** for database migrations. The alternative is `metadata.create_all` plus hand-written SQL for later
    changes. Alembic adds one tool but keeps schema history honest once data exists.
- **Rejected:** an ERPNext client library such as `frappeclient`. It is thin, would hide compare-and-set and error
  typing, and the REST surface Keel needs is small and proven by stage 1.

**Files and services affected.**
- New: `pyproject.toml` (workspace), `packages/keel_spec`, `packages/keel_erpnext`, `packages/keel_config`,
  `tests/` (unit, integration), `compose/keel/` (Postgres), `.pre-commit-config.yaml`, `docs/adr/0008-…` (D-05) and
  ADRs for any new dependency, `bench/cases/001/requirements.*` (see decision 1), `docs/phase-reports/phase-2.md`.
- Updated: CLAUDE.md "Commands", `tasks.md`, `status.md`, `setup-guide.md` (Postgres).
- Services: a local Postgres container, plus the scratch bench as today. The live bench is only ever read.

**Dependencies.** None external. Everything runs locally. The Phase 1 scripts `new_empty_site.sh` and the clone script
are reused as test fixtures.

**Risks and security:**
- **Scope:** this is the largest phase so far. Mitigation: the order above, each step usable on its own, and the
  read-only diff (step 4) is useful even if apply slips.
- **Writing to the wrong site:** the engine has write credentials. Mitigation: the same scratch-only guard as the
  stage-1 probes, with negative tests. Live writes don't exist in this phase. The scratch API key lives only in
  `compose/scratch/.env`.
- **Partial applies:** mitigated by the operations log, crash-resume and undo tests. DocType DDL can't be rolled back,
  so those steps are logged and resumed, never "rolled back".
- **Mapping questions** that are really requirements questions, such as "Department Heads approve their own
  department only" (case-001 policy 5.2) when D-05 forbids writing User Permissions. These become open questions in
  the spec, not guesses.
- **Secrets:** Postgres and ERPNext credentials only in local `.env` files. No secret in logs, test fixtures or the
  operations log (a test checks the log contents).

**Deliverables.**
- `keel_spec`, `keel_erpnext` and `keel_config` with unit and integration tests.
- The operations log in Postgres.
- A CLI for plan / diff / apply / undo against scratch.
- Case-001 Harrison built on scratch from its spec.
- ADRs.
- `phase-2.md`.

**Acceptance criteria:**
1. On a new empty scratch site, `apply` of a spec yields a site whose read-only diff against that spec is empty.
2. A second `apply` produces an all-"none" plan and makes zero writes (counted from the operations log and ERPNext
   Version rows).
3. An edit made by another session between plan and apply is detected as a conflict. Nothing is overwritten, the
   operation is recorded as failed/conflict, and the run status is needs_human.
4. Every write has an idempotency key, before- and after-state and `modified` in the operations log. A crash
   injected mid-apply resumes without re-applying any operation. Undo restores the before-state, and an undo after
   someone else's edit ends as undo_conflict.
5. Apply refuses a spec whose requirements hash differs from the approved one.
6. Negative tests: the engine refuses live targets, never deletes a posted document, and deletes config only as
   explicit plan items.
7. Case-001 Harrison builds on scratch from its spec, and the planted $5,000 is the only intended difference.
8. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pyright` all run, with their
   actual results reported.

**Decisions I need from you before Phase 2 starts:**
1. **Who writes the case-001 requirements spec** (the input to step 7)?
   - **(a) You.** It then doubles as your M5 gold requirements, once step 2 fixes the schema. This is my
     recommendation: it keeps gold independent and mirrors gate 1 (a human approves requirements).
   - **(b) Me**, labelled as a test fixture. Then your M5 must be written without looking at it, which is hard to
     guarantee. It would also put model-written requirements next to the gold.

   My own engine tests use small synthetic specs either way.
2. **Spec format:** YAML with PyYAML `safe_load` (recommended, easier for you to write), or JSON (no dependency).
3. **Migrations:** Alembic (recommended) or `create_all`.
4. **pydantic-settings:** yes (recommended) or hand-written settings.
5. **How live gets the matching Harrison** at the end of Phase 2. Decided then; options listed now:
   - restore the scratch-built site's backup into the live bench (recommended: no Keel write path into live is
     needed, so the invariant stays clean);
   - or rebuild live by hand from the spec.

**What you must do manually:**
- Approve this proposal and answer decisions 1–4.
- If 1(a): write the case-001 requirements spec once step 2 is done.
- M2a (FY 2027 before 2026-12-31).
- Later: M4, M5, M7, M8 before Phase 4.
