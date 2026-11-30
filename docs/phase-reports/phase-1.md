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
