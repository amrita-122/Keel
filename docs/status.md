# Status

Updated: 2026-11-25 (session 1)

**Current phase:** Phase 1 (brief stage 1), approved 2026-11-25, in progress on branch `stage-1-erpnext`.
Plan: [session-0-report.md §8](session-0-report.md#8-phase-1-proposal) · tasks: [tasks.md](tasks.md).

## Done this session
- First commit `a5df1da` on `main` (docs, CLAUDE.md, `.claude/`, `.gitignore`). Empty `.gitkeep` folders not committed.
- T1.3 uv 0.13.10 checked.
- T1.5: pinned frappe_docker v4.2.0 and ERPNext v16.53.0.
- `compose/live/env.example` and `compose/scratch/env.example` written (placeholders only). Amrita created both `.env` files.
- T1.6: live bench running (`compose/bench.sh live`), site `harrison.localhost` at http://harrison.localhost:8080.
  P19 answered: native arm64 (frappe_docker forces amd64; `compose/keel-arm64.yaml` overrides it).

- Setup wizard done on the third run (Town of Harrison, TOH, CAD, Standard with Numbers, FY 2026). Rows 1–10 of
  [stage1-harrison-config-log.md](stage1-harrison-config-log.md). Docker memory 12.89 GiB (Amrita's choice).
- T1.7: scratch bench sealed (no egress, verified by test), gateway on 127.0.0.1:8081, test site `scratch-test.localhost`.

- T1.8: probe project `erp/stage1/`, guard tests 8/8. P03 (row 3) partial: stale `modified` rejected (417) only when sent.

- 2026-11-29: live `.env` had lost its settings (text pasted over them). Recreated by Amrita. DB root and Administrator
  passwords reset to match (`compose/reset-db-root.sh`, tested on scratch first).
- M2 finished at Amrita's request (config log rows 38–41): Fund repaired, 3 test users, PO workflow with 5 transitions.

## Waiting on Amrita
- M3: Harrison documents (budget sheet, approval matrix with $2,500, policy). M6 is done by design (workflow uses $5,000).

## Next task
Probes that need no Harrison config: P12 (email/scheduler on one site), P01 empty-site clone time, P20 backup access.

## Risks
- Both benches use ~1.9 GiB idle out of 12.89 GiB. P18 measures the peak under load.
