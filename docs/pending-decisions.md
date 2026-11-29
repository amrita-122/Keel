# Pending decisions

This file lists decisions waiting for Amrita's approval. Each item gives the problem, the options with pros and cons, a recommendation, and the
cost, security and maintenance impact. Nothing here is applied until it is approved. When an item is approved, it moves to an ADR in
[adr/](adr/) or becomes a task, and is removed from this file.

**Open items:**

### D-14 · Live budgets never stop a purchase order (found 2026-11-29)
**Problem.** All four live budgets have `action_if_annual_budget_exceeded_on_po = Stop` but
`applicable_on_purchase_order = 0`, so ERPNext never checks them on a PO (stage1-findings row 10; on a clone, $14,000 of POs
were approved against a $3,600 budget). Options:
- **A. Keep it as a second real defect on the hand-built site.** Keel's audit should find it next to the planted $5,000 vs $2,500
  mismatch. Pro: a realistic, unplanted finding. Con: Slice 1 scope is one mismatch (brief §18 stage 4), so the demo must
  explain the extra one.
- **B. Fix it on live** (cancel and amend each budget with the PO and MR checkboxes on). Pro: S1 ("an over-budget PO is blocked")
  can pass on a plain clone. Con: loses a natural finding.
- **Recommendation: B for now, and record the defect as a KeelBench case idea.** S1 is the stage-1 "done when", and it needs a working Stop.
  Cost: none. Security: none. Maintenance: none. Amrita decides (her budgets).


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
