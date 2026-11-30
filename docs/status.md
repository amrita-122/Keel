# Status

Updated: 2026-11-30 (end of session 2)

**Current phase:** Phase 1 (brief stage 1) complete; report written. **Phase 2 proposed, not approved.** Branch `stage-1-erpnext`.
Plan: [session-0-report.md §8](session-0-report.md#8-phase-1-proposal) · per-task results: [tasks.md](tasks.md) ·
answers: [stage1-findings.md](stage1-findings.md) · live config: [stage1-harrison-config-log.md](stage1-harrison-config-log.md).

## Built and verified
- Live bench `compose/bench.sh live` → `harrison.localhost:8080` (ERPNext 16.53.0 / Frappe 16.55.1, native arm64).
- Scratch bench `compose/bench.sh scratch` → 127.0.0.1:8081 only, no egress. Clone: `erp/stage1/clone_live_to_scratch.sh <name>.localhost`.
- Probes: `cd erp/stage1 && uv run pytest` → 38 passed (guard, P03, P06–P11, P13, P14, P17, P21, P22), on a fresh clone each run.
- D-14 applied on live by Claude at Amrita's approval: budgets revised with MR + PO checks on (config log row 43).
- All 22 rows answered; row 18 only with a Keel placeholder (~2.6 GiB peak of 12.89 GiB).
- Case 001 documents written by Claude at Amrita's request (`bench/cases/001/`, ADR 0007). S1–S4 pass as probes.
- Main finding: any user can submit a PO directly and skip approval; approvers can self-approve on live. Kept for Keel to find (D-15 = B). D-16 = B → ADR 0006 (keel_evidence for the demo).

## Waiting on Amrita
- **Approve the Phase 2 proposal** ([phase-1.md](phase-reports/phase-1.md#phase-2-proposal-brief-stage-2-config-engine)) and answer its decisions 1–4.
- Review the case-001 documents.
- M2a: FY 2027 before 2026-12-31. M4 acceptance examples (hers, before Phase 4).

## Next tasks (new session)
1. Nothing until Phase 2 is approved. Then step 1 of the proposal (workspace, pins, Postgres, D-05 ADR).

## Risks
- ~2.4 GiB idle of 12.89 GiB (P18). Rollback does not undo DocType DDL (Gotchas). `.env` files are only on this Mac.
