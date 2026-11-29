# Status

Updated: 2026-11-29 (end of session 2)

**Current phase:** Phase 1 (brief stage 1), approved 2026-11-25, in progress on branch `stage-1-erpnext`.
Plan: [session-0-report.md §8](session-0-report.md#8-phase-1-proposal) · per-task results: [tasks.md](tasks.md) ·
answers: [stage1-findings.md](stage1-findings.md) · live config: [stage1-harrison-config-log.md](stage1-harrison-config-log.md).

## Built and verified
- Live bench `compose/bench.sh live` → `harrison.localhost:8080` (ERPNext 16.53.0 / Frappe 16.55.1, native arm64).
- Scratch bench `compose/bench.sh scratch` → 127.0.0.1:8081 only, no egress. Clone: `erp/stage1/clone_live_to_scratch.sh <name>.localhost`.
- Probes: `cd erp/stage1 && uv run pytest` → 23 passed (guard, P03, P06, P09, P10), on a fresh clone each run.
- D-14 applied on live by Claude at Amrita's approval: budgets revised with MR + PO checks on (config log row 43).
- Rows answered: 2, 4, 5, 6, 9, 10, 12, 15, 19, 20. Partial: 1, 3. Open: 7, 8, 11, 13, 14, 16–18, 21, 22.
- Main finding: any user can submit a PO directly and skip approval; approvers can self-approve on live (D-15).

## Waiting on Amrita
- **D-15** in [pending-decisions.md](pending-decisions.md): self-approval on live, and the direct-submit gap.
- M3: Harrison documents (approval matrix with $2,500). M2a: FY 2027 before 2026-12-31.

## Next tasks (new session)
1. Rows 13 and 14 (transitions over API, the five evidence states; P06 adds the direct-submit state), then 7, 11, 17, 21, 22.
2. Row 3 re-check on Budget and Workflow; P01 with seeded transactions on a scratch clone; P18 peak memory.
3. S4 (planted mismatch, after M6). Then C1–C4 to close the phase.

## Risks
- ~1.9 GiB idle of 12.89 GiB. Rollback does not undo DocType DDL (Gotchas). `.env` files are only on this Mac.
- Scratch site `harrison-d14.localhost` (D-14 test clone) is still on the scratch bench; safe to drop.
