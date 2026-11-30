# Pending decisions

This file lists decisions waiting for Amrita's approval. Each item gives the problem, the options with pros and cons, a recommendation, and the
cost, security and maintenance impact. Nothing here is applied until it is approved. When an item is approved, it moves to an ADR in
[adr/](adr/) or becomes a task, and is removed from this file.

**Open items:**

### D-17 · Live Harrison differs from the case-001 documents in more than the planted threshold (found 2026-11-29)
**Problem.** Slice 1 expects live to match the documents except the planted $5,000 vs $2,500 (roadmap). Today it differs in:

| # | Documents (bench/cases/001) | Live harrison.localhost | Kind |
|---|---|---|---|
| 1 | Tier 1 ≤ $2,500 Department Head | `< 5000` Purchase Manager | **planted (keep)** |
| 2 | Self-approval forbidden (policy 5.4) | allowed (D-15 = B) | real defect, kept by D-15 |
| 3 | 6 departments: Clerk and Administration, Finance, Human Resources, Public Works, Parks and Recreation, Fire Services | cost centres Sales, Marketing, Accounting, Human Resource (+ Main) | structure |
| 4 | 40 budget lines, accounts `10-<dept>-<object>` (19 object codes), annual Stop, no monthly limit | 4 budgets, 2 accounts from the standard chart, monthly Warn | structure / budgets |
| 5 | Tier 3 > $25,000 CAO | no tier 3, no CAO role or user | approval rule |
| 6 | Department Heads approve their own department only (5.2) | one Purchase Manager approves every department | approval scope |
| 7 | Next-tier approval when self-requisitioned; emergency purchases; quotations | not configurable natively | open questions for Keel, not config |

Options:
- **A. Align live now** (rows 3–6) with a script tested on a clone first, like rows 38–43. Pro: Slice 1 shows the planted
  mismatch plus only the D-15 defect. Con: a large Claude-made change to the "hand-built" site, and it duplicates what
  the Phase 2 config engine is for.
- **B. Build the aligned Harrison with the Phase 2 config engine**, from a requirements spec for case 001, then re-plant
  $5,000 by hand. Pro: the engine's own "done when" (build a site from the spec) gets a real target; no throwaway
  script. Con: until then, an audit of live reports rows 3–6 too.
- **C. Keep rows 3–6 as findings.** Con: Slice 1 stops being "one planted mismatch"; the demo is noisy.
- **Recommendation: B**, decided in the Phase 2 proposal. Nothing in Phase 1 needs rows 3–6 aligned (S4 already shows a
  $3,000 PO going to the department head, P09). Cost: none now. Security: none. Maintenance: B avoids a one-off script.


Resolved 2026-11-29: D-16 → option B, recorded as [ADR 0006](adr/0006-keel-evidence-built-for-demo.md).

Resolved 2026-11-29: D-15 → option B. Live keeps `allow_self_approval = 1` and the direct-submit gap as real defects for
Keel's audit to find (stage1-findings row 6, evidence P06). The audit checks (self-approved POs; submitted POs with a
Version `docstatus 0 → 1` but no Workflow comment; approved POs whose total changed later) go into the Phase 2 proposal (tasks C4).
Resolved 2026-11-29: D-14 → option B, applied on live (config log row 43). Keep "budget Stop configured but not applicable on PO" as a KeelBench case idea for M7.

Resolved 2026-11-24 (session 0 review, D-01…D-13):
- D-01 (file-name case) and D-03 (PDF brief, now gitignored in `docs/.gitignore`): done by Amrita.
- D-02 (.claude/ setup): applied.
- D-04 → [ADR 0002](adr/0002-historical-transactions-regression.md).
- D-07 → [ADR 0003](adr/0003-promotion-token-binds-fingerprint.md).
- D-09 → [ADR 0004](adr/0004-repair-claim-wording.md); the code check is a stage-6 task.
- D-10 → [ADR 0005](adr/0005-slice-1-includes-extraction-and-eval.md).
- D-13 → [ADR 0001](adr/0001-baseline-brief-section-19.md).
- D-05, D-06, D-08: approved, recorded in the [ADR index](adr/README.md#approved-on-2026-11-24-no-adr-written-yet) until their ADRs are written.
- D-11: added to [stage1-findings.md](stage1-findings.md#additions-approved-after-session-0).
- D-12: the errata stay in [architecture-review.md](architecture-review.md). The brief is unchanged.
