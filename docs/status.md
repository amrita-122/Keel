# Status

Updated: 2026-11-29 (session 1)

**Current phase:** Phase 1 (brief stage 1), approved 2026-11-25, in progress on branch `stage-1-erpnext`.
Plan: [session-0-report.md §8](session-0-report.md#8-phase-1-proposal) · tasks: [tasks.md](tasks.md) (per-task results).

## Built and verified
- Live bench `compose/bench.sh live`, site `harrison.localhost:8080`. ERPNext 16.53.0 / Frappe 16.55.1, native arm64 (row 19).
- Scratch bench `compose/bench.sh scratch`, sealed (no egress, verified), gateway 127.0.0.1:8081, site `scratch-test.localhost`.
- Probe project `erp/stage1/` (`uv run pytest`: 9 passed). Row 3 partial: stale `modified` rejected only when sent.
- Clone live → scratch: `erp/stage1/clone_live_to_scratch.sh <name>.localhost`, 14.1 s. Rows 12 and 20 answered, row 1 partial.
- Harrison config: see [stage1-harrison-config-log.md](stage1-harrison-config-log.md). Rows 38–41 (Fund repair, 3 test users,
  PO workflow) were done by Claude at Amrita's request, not by hand.
- 2026-11-29: the live `.env` lost its settings (text pasted over them). Amrita recreated it, and the DB root and
  Administrator passwords were reset to match (`compose/reset-db-root.sh`, proven on scratch first).

## Waiting on Amrita
- M3: Harrison documents (budget sheet, approval matrix with $2,500, policy). Third tier and more funds come from it.

## Next task
P01 second half (seed a few thousand transactions on a clone), then P06/P09/P13/P02/P10/P15 on `harrison-clone.localhost`.

## Risks
- Both benches use ~1.9 GiB idle out of 12.89 GiB. P18 measures the peak.
- FY 2026 ends 2026-12-31 (task M2a).
