# Status

Updated: 2026-11-29 (end of session 1, handover)

**Current phase:** Phase 1 (brief stage 1), approved 2026-11-25, in progress on branch `stage-1-erpnext`.
Plan: [session-0-report.md §8](session-0-report.md#8-phase-1-proposal) · per-task results: [tasks.md](tasks.md) ·
answers: [stage1-findings.md](stage1-findings.md) · live config: [stage1-harrison-config-log.md](stage1-harrison-config-log.md).

## Built and verified
- Live bench `compose/bench.sh live` → `harrison.localhost:8080` (ERPNext 16.53.0 / Frappe 16.55.1, native arm64).
- Scratch bench `compose/bench.sh scratch` → 127.0.0.1:8081 only, no egress (verified).
- Clone live → scratch with hygiene: `erp/stage1/clone_live_to_scratch.sh <name>.localhost` (14 s; live admin password → 401).
- Probes: `cd erp/stage1 && uv run pytest` (guard + P03). Workflow/budget results come from `erp/stage1/explore/*.py`
  (exploratory, **not yet pytest assertions**).
- Checklist rows answered: 2 (budget case), 9, 12, 15 (stages), 19, 20. Partial: 1, 3, 4, 6, 10. Open: 5, 7, 8, 11, 13, 14, 16–18, 21, 22.
- Harrison config rows 38–42 were done by Claude at Amrita's request, not by hand.

## Waiting on Amrita
- **D-14** in [pending-decisions.md](pending-decisions.md): live budgets never stop a PO. Fix on live, or keep as a defect?
- M3: Harrison documents (approval matrix with $2,500). M2a: FY 2027 before 2026-12-31.

## Next tasks (new session)
1. Turn `explore/workflow_routing.py` and `budget_stop.py` into pytest probes with evidence (rows 2, 6, 9, 10, 15).
2. Self-approval with `allow_self_approval = 0` (row 6); actual-expense Stop (row 10); Fund budget submit and enforce (rows 4, 5).
3. Rows 13, 14, 7, 11, 17, 21, 22, then P01 with seeded transactions and P18 peak memory. Scenarios S1–S4.

## Risks
- ~1.9 GiB idle of 12.89 GiB. Rollback does not undo DocType DDL (Gotchas). `.env` files are only on this Mac.
