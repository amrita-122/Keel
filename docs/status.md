# Status

Updated: 2026-11-25 (session 1)

**Current phase:** Phase 1 (brief stage 1), approved 2026-11-25, in progress on branch `stage-1-erpnext`.
Plan: [session-0-report.md §8](session-0-report.md#8-phase-1-proposal) · tasks: [tasks.md](tasks.md).

## Done this session
- First commit `a5df1da` on `main` (docs, CLAUDE.md, `.claude/`, `.gitignore`). Empty `.gitkeep` folders not committed.
- T1.3 uv 0.13.10 checked. T1.4 Docker memory set to 8 GB by Amrita.
- T1.5: pinned frappe_docker v4.2.0 and ERPNext v16.53.0.
- P19: Docker Hub lists arm64 images (partial; native run confirmed when the bench starts).
- `compose/live/env.example` and `compose/scratch/env.example` written (placeholders only). Amrita created both `.env` files.
- T1.6: live bench running (`compose/bench.sh live`), site `harrison.localhost` at http://harrison.localhost:8080.
  P19 answered: native arm64 (frappe_docker forces amd64; `compose/keel-arm64.yaml` overrides it).

## Waiting on Amrita
1. Log in at http://harrison.localhost:8080 as Administrator and confirm it works.
2. Check the Docker memory setting: Docker reports 12.89 GiB, not 8 GB.

## Next task
T1.7: scratch bench on an internal network (no egress).

## Risks
- 8 GB for Docker may be tight for two benches plus Postgres. P18 measures it. Run the scratch bench only when needed.
