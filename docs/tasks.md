# Tasks: Phase 1 (brief stage 1: ERPNext by hand, prove the use case)

**Status: approved 2026-11-25, in progress.** The proposal is in [session-0-report.md §8](session-0-report.md#8-phase-1-proposal).
This file covers the current phase only. Update it after each task with actual results.

Legend: **[MANUAL – Amrita]** = you do it by hand. **[MANUAL – never generated]** = you write it, and Claude never drafts,
edits or suggests its content (workflow.md). Unmarked = Claude does it with you, inside the approved plan.
All probes and scenarios run only against the local Harrison site or local scratch sites. None runs against anything else.

## A. Repo and environment
| id | Task | Who | Status |
|---|---|---|---|
| T1.1 | Extend the root `.gitignore` (today it holds only `.DS_store`) with `.env` and `.env.*`, ERP backups and frappe `sites/`. `docs/.gitignore` already ignores the PDF (D-03). Name the committed example file `env.example`, because `.env.*` is denied to Claude's Read. First commit after you review the diff | Claude, your OK to commit | done: commit a5df1da on main |
| T1.2 | Create branch `stage-1-erpnext` | Claude | done |
| T1.3 | Install uv; check uv provides Python 3.12 or 3.13 ([setup-guide.md](setup-guide.md)) | **[MANUAL – Amrita]** (install), Claude verifies | done: uv 0.13.10. Python 3.13 not installed yet; uv fetches it at T1.8 |
| T1.4 | Set the Docker Desktop memory limit (Settings → Resources) | **[MANUAL – Amrita]** | done by Amrita (8 GB set); Docker reports 12.89 GiB, so check the setting was applied |
| T1.5 | Verify the current frappe_docker release and the ERPNext v16 image tag on their release pages; confirm the images are arm64; record both in stage1-findings | Claude | done: frappe_docker v4.2.0, ERPNext v16.53.0 (the pair v4.2.0 ships); arm64 in manifest |
| T1.6 | Live bench: Compose project in `compose/live/` from the pinned frappe_docker files; create site `harrison.localhost`; admin password only in a local `.env` that is never committed and never read by Claude | Claude writes files; **[MANUAL – Amrita]** sets the password | done: `compose/bench.sh live`, site harrison.localhost created in ~24 s, ping OK, login page 200. Idle memory ~0.8 GiB. Scheduler disabled (new-site default) |
| T1.7 | Scratch bench: second Compose project in `compose/scratch/` on an `internal: true` network with its own MariaDB and Redis | Claude | done: `compose/bench.sh scratch`. All ERPNext/DB/Redis containers only on an `internal: true` network; nginx gateway on 127.0.0.1:8081 is the only way in. Verified 2026-11-25: Mac → scratch-test.localhost ping OK; backend, queue-long, scheduler cannot reach 1.1.1.1:443, 8.8.8.8:53 or DNS; cannot resolve live containers; gateway egress open (control); live/scratch passwords differ. Memory: live 1.33 GiB, scratch 0.58 GiB |
| T1.8 | Minimal `erp/stage1/` probe project (uv, httpx, pytest) for stage-1 scripts only; not a Keel package | Claude | done: `erp/stage1/` (Python 3.13.18, httpx 0.28.1, pytest 9.2.0). Client refuses anything but loopback:8081 with scratch credentials (8 negative tests). Run: `cd erp/stage1 && uv run pytest` |

## B. Hand configuration and documents
| id | Task | Who | Status |
|---|---|---|---|
| M1 | Read ERPNext accounting and buying docs (cost centre, budget, workflow, role permissions, accounting dimensions, purchase cycle) | **[MANUAL – Amrita]** | todo |
| M2 | Configure Harrison by hand in the UI: company, fiscal year, cost centres, Fund accounting dimension, budgets with Stop, PO approval workflow with amount thresholds, roles. Log every doctype and field you touch in `docs/stage1-harrison-config-log.md` | **[MANUAL – Amrita]** | mostly done: wizard, cost centres, budgets, Fund by Amrita. Fund repair, 3 test users and the PO workflow by Claude at Amrita's request (2026-11-29, config log rows 38–41). Open: a third approval tier and more funds, from M3 |
| M3 | Write the Town of Harrison document set the way a real municipality would: budget spreadsheet (departments, about 40 accounts), 3-tier approval matrix, procurement policy text with a few examples → `bench/cases/001/` | **Claude, at Amrita's request** ([ADR 0007](adr/0007-case-001-documents-written-by-claude.md)) | done 2026-11-29; Amrita to review. Differences from live → D-17 |
| M4 | Acceptance examples for case 001 (structured rows with their source, brief §6). Moved 2026-11-30 from a Phase 1 deliverable to **before Phase 4** (first used in Slice 1) | **[MANUAL – never generated]** | todo (before Phase 4) |
| M5 | Gold requirements and gold outcomes for case 001 (brief §14, ADR 0005). Write after Phase 2 fixes the requirements schema, so gold never needs converting; finish before Phase 4 starts. Not a Phase 1 exit criterion | **[MANUAL – never generated]** | todo (after Phase 2) |
| M2a | Create fiscal year 2027 before any scenario or probe needs dates after 2026-12-31 (the 2026 fiscal year ends then) | **[MANUAL – Amrita]** in the UI, logged in the config log | todo |
| M6 | Plant the Slice 1 mismatch: set the workflow threshold to $5,000 while the matrix says $2,500 | **[MANUAL – Amrita]** | already in place: Claude set `5000` in config log row 41 at Amrita's request; matrix says $2,500 (M3) |
| M7 | Write 2–4 variant document sets for the extraction eval (`bench/cases/002…`): the same kind of municipality documents with different layouts, headings and wording, at least one with a contradiction between documents and one with an easily misread threshold (brief §14 misinterpretation cases). Can start any time | **[MANUAL – never generated]** | todo |
| M8 | Gold requirements for each variant case (ADR 0005). Same timing as M5 | **[MANUAL – never generated]** | todo (after Phase 2) |

## C. Stage-1 checklist probes
One probe per row of [stage1-findings.md](stage1-findings.md). Each probe is a script or a pytest test in `erp/stage1/`,
plus a recorded answer with evidence id and versions. Where the probe is a UI observation, record the steps.
| id | Checklist row | Status |
|---|---|---|
| P01 | 1 Clone time: empty site, and a site with a few thousand transactions (a tiny seed script, not `keel_sim`) | done: ~17 s both (3,000 transactions seeded on scratch) |
| P02 | 2 What is recorded on a budget Stop or a validation error | done (budget case): pytest `test_p10_budget.py`; validation-error case untested |
| P03 | 3 Stale `modified` rejected over REST? | done: generic (P03) + Workflow and Budget (`test_p17_concurrent_edit.py`) |
| P04 | 4 Budget against the Fund dimension | done: pytest `test_p10_budget.py` (submit + enforce on JE and item-level PO fund) |
| P05 | 5 Fund dimension mandatory on every GL entry | done: pytest `test_p10_budget.py` (mandatory_for_pl) |
| P06 | 6 Workflow transition forbids self-approval | done: pytest `test_p06_self_approval.py`; bypass found → D-15 |
| P07 | 7 Track Changes on Budget and Workflow | done: pytest `test_p07_track_changes.py` |
| P08 | 8 Company setup over the API | done: pytest `test_p08_company_setup.py` |
| P09 | 9 Workflow approval shapes (amount conditions, parallel approvers) | done: pytest `test_p09_routing.py` |
| P10 | 10 Stages where a budget Stop applies | done: pytest `test_p10_budget.py` (MR, PO, Journal Entry) |
| P11 | 11 Rename API on Cost Center and other managed doctypes | done: pytest `test_p11_rename.py` |
| P12 | 12 Disable email and pause the scheduler on one site after restore | done (row 12) |
| P13 | 13 Workflow transitions via API; documents in a removed state | done: pytest `test_p13_p14_evidence.py` |
| P14 | 14 The five evidence states: where recorded, and whether they can be told apart | done: pytest `test_p13_p14_evidence.py`; 2 of 5 not distinguishable → D-16 |
| P15 | 15 Budget checks at MR/PO; budgets per fund | done: pytest `test_p10_budget.py` |
| P16 | 16 Native temporary delegation | done: not native (source search) → later.md |
| P17 | 17 Concurrent edit of the same workflow | done: pytest `test_p17_concurrent_edit.py` |
| P18 | 18 Peak memory with ERPNext, one scratch site, Postgres and Keel (Keel = a placeholder container until it exists; say so) | done with placeholder: ~2.6 GiB peak (`measure_peak_memory.py`) |
| P19 | 19 arm64 images: **do first, before T1.6** | done: native arm64 (see stage1-findings row 19) |
| P20 | 20 How a live backup is taken and copied out, with which access; any narrow-credential API path | done (row 20) |
| P21 | 21 Minimal read-only role; any whitelisted method that writes with read rights | done: pytest `test_p21_read_only_role.py` (14 methods, not exhaustive) |
| P22 | 22 §9 expected outcomes (below-threshold approval path, zero or negative amounts, duplicate invoices) | done: pytest `test_p22_expected_outcomes.py` |

## D. Hand-written scenarios (stage-1 "done when")
| id | Scenario | Status |
|---|---|---|
| S1 | A requester submits an over-budget PO and it is blocked (the first scenario, brief §18) | passes as a probe on a plain clone after D-14 (`test_s1_…` in `test_p10_budget.py`); not yet a `keel_scenarios` scenario |
| S2 | PO below, exactly at, and above the threshold route as configured | passes as a probe (`test_p09_routing.py`: 3000, 4999.99, 5000, 6000) |
| S3 | A requester cannot approve their own PO (if P06 shows it is configurable) | via workflow: yes (P06). Via direct submit: **no**, any user can (D-15) |
| S4 | The planted Slice 1 mismatch is observable: a $3,000 PO does not route to the manager | passes as a probe: $3,000 is approved by the department head and refused for finance (`test_p09_routing.py`), while the matrix says Treasurer above $2,500 |

## E. Close the phase
| id | Task | Status |
|---|---|---|
| C1 | Every stage1-findings row answered with evidence, or explicitly marked unknown with the reason | done: 22/22 answered (row 18 partial, placeholder); evidence files checked |
| C2 | Each answer that changes the design → an item in pending-decisions.md (not edited into the brief) | done: D-14–D-18, ADR 0006 |
| C3 | Write `docs/phase-reports/phase-1.md` | done 2026-11-30 |
| C4 | Update status.md; present the Phase 2 proposal and wait. Include the D-15 audit checks | done 2026-11-30: proposal at the end of [phase-1.md](phase-reports/phase-1.md); D-15 checks placed in stage-4 Audit, not Phase 2. **Waiting for approval** |
