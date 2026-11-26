# Session 0 report (2026-11-23)

Phase 0 covered planning only: no code, no installs, no commits. This file now holds just the **Phase 1 proposal (§8)**.
Everything else from session 0 lives in its own file:

- Findings and fit review: [architecture-review.md](architecture-review.md) (A-ids)
- Decisions D-01…D-13 and where each ended up: [pending-decisions.md](pending-decisions.md), [adr/](adr/README.md)
- Phase sequence and Slice 1: [roadmap.md](roadmap.md) · Phase 1 tasks: [tasks.md](tasks.md)
- Prerequisites and the machine check: [setup-guide.md](setup-guide.md) · Stage-1 questions: [stage1-findings.md](stage1-findings.md)
- Settled decisions and scope: brief §19 and §3 (not repeated here)

## 7. Deferred `.claude/` items
The approved `.claude/` setup is applied; the files themselves are the record. Still to come, each needing approval:
- Phase 2: a ruff-format hook on edited `.py` files only, without `|| true`, once `pyproject.toml` exists. Revisit the sandbox:
  Bash deny rules are not a security boundary (Claude Code docs, read 2026-11-23).
- Phases 2–3: path-scoped rules for `keel_erpnext/`+`erp/` and `keel_mcp_erp/`+`keel_api/` containing links only.
- Phase 3: a read-only `security-reviewer` agent for token, MCP and promotion diffs.

## 8. Phase 1 proposal
*Revised 2026-11-24 after the decisions on D-01…D-13. Not approved. Phase 1 has not started.*

**What and why.** Brief stage 1: run ERPNext v16 locally, configure the Town of Harrison procurement setup by hand,
and answer every stage-1 checklist item (rows 1–18 from §20 and rows 19–22 from D-11) with evidence. This is the go/no-go gate.
Every ERPNext behaviour the design depends on is still unverified: budgets per fund, self-approval, stale-save
rejection, evidence states, clone time, backup access and read-only role scope. If ERPNext cannot support the rules or expose the
evidence, the use case is redesigned before any agent code is written.

**How it fits the architecture.** Phase 1 sets up the live-bench and scratch-bench topology from brief §7 (isolation layer 1). It also produces
the first case (`bench/cases/001`), which Slice 1 and the ADR 0005 extraction eval need, and `stage1-findings.md`, which
every later stage reads. Its answers confirm or reopen D-05 (row 4 and the User Permission fields), D-06 (row 20) and
the erp-inspect role design (row 21). No Keel package is built.

**Approach.**
1. Check images on arm64 first (row 19). If only amd64 images exist, I stop and report the emulation cost before going on.
2. Bring up the live bench and the scratch bench with pinned frappe_docker Compose files.
3. You configure Harrison by hand in the UI and log every doctype and field (M2).
4. Write small probe scripts and pytest checks in `erp/stage1/` that call ERPNext's REST API with httpx, one per checklist row, run
   only against the local Harrison and scratch sites. Each answer is recorded with versions and an evidence id. Anything unclear is recorded
   as unknown, with the reason.
5. Write hand-written scenarios S1–S4, including the planted Slice 1 mismatch.

**Technologies and alternatives.**
- frappe_docker Compose (chosen, brief §15) vs a native bench install. Compose gives the two-bench isolation from §7 and matches
  the AWS plan. A native install would avoid any arm64 image question but would give no isolation topology.
- Docker Desktop (installed) vs OrbStack or Colima. Stay on Docker Desktop unless row 18 shows memory pressure.
- Probe tooling: uv, httpx and pytest, which are already in the stack. Nothing new is added.

**Files and services affected.**
- New files: root `.gitignore`, `compose/live/`, `compose/scratch/`, `erp/stage1/` (probes and a seed script),
  `docs/stage1-harrison-config-log.md`, `bench/cases/001/` and the variant cases (your documents), `docs/phase-reports/phase-1.md`.
- Updated files: `docs/stage1-findings.md`, `docs/tasks.md`, `docs/status.md`.
- Services: the live bench (ERPNext, MariaDB, Redis, workers, scheduler) and the scratch bench on an internal network, all local.

**Dependencies.** uv (T1.3), the pinned frappe_docker tag and ERPNext v16 image (T1.5, row 19), and the root `.gitignore` before
the first commit (T1.1).

**Risks and security.**
- arm64 availability (row 19). Emulated images would make the timing and memory figures unrepresentative.
- Memory: two benches plus Postgres. Row 18 measures it. The scratch bench runs only when needed.
- Backups are taken by hand in this phase using container exec through the Docker socket, which is root over both
  benches (setup-guide). Row 20 records exactly what access was needed. The fixed-command helper itself is built in
  stage 3 (D-06), not now.
- Secrets: the admin password and API keys go only in local `.env` files, which are gitignored and denied to Claude's Read.
  The committed example file is `env.example`. All data is synthetic.
- Nothing touches any system other than local containers. No scenario runs against anything but local sites.

**Deliverables.**
- Running live and scratch benches with the Harrison site.
- Probe scripts with recorded results for rows 1–22.
- Scenarios S1–S4.
- `stage1-findings.md` fully answered, including the native-limitations and custom-functionality logs.
- The Harrison config log.
- The case 001 document set and acceptance examples (yours).
- `phase-reports/phase-1.md`.

**Acceptance criteria.**
1. Brief §18 stage 1 "done when": the hand-written scenarios pass on the hand-built site, every checklist item (1–22) has a
   recorded answer, and the planted Slice 1 mismatch is confirmed to be observable.
2. Each answer cites an evidence id and the ERPNext and Frappe versions. Unknown answers state why.
3. Every finding that changes the design is written to pending-decisions.md and not applied silently.
4. The phase-1 report shows the exact commands run and their actual results.
5. Gold data (M5, M8) is **not** a Phase 1 exit criterion. It is written after Phase 2 fixes the requirements schema.

**What you must do manually.**
- Install uv (T1.3).
- Set the Docker Desktop memory limit (T1.4).
- Set the site admin password in `.env` (T1.6).
- Read the ERPNext docs (M1).
- Configure Harrison in the UI and log it (M2).
- Write the Harrison document set (M3) and its acceptance examples (M4).
- Plant the Slice 1 mismatch (M6).
- Start the variant document sets for the extraction eval if you want to (M7, due before Phase 4).
- Approve the first commit (T1.1).

M3, M4, M5, M7 and M8 are written by you only. Claude never drafts, edits or suggests their content.
