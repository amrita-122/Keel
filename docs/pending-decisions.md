# Pending decisions

This file lists decisions waiting for Amrita's approval. Each item gives the problem, the options with pros and cons, a recommendation, and the
cost, security and maintenance impact. Nothing here is applied until it is approved. When an item is approved, it moves to an ADR in
[adr/](adr/) or becomes a task, and is removed from this file.

**Open items:**

### D-16 · Two of the five evidence states leave no trace in ERPNext (found 2026-11-29)
**Problem.** Row 14 (evidence P14): budget-blocked looks exactly like awaiting approval, and a technical failure looks
exactly like never submitted. Brief §9 expected an Error Log entry for a technical failure; there is none. The brief's
rules already say unconfirmed categories are reported as "unknown", so nothing breaks. But without extra evidence, Keel's
Investigate can confirm only 3 of 5 states. Options:
- **A. Keep `keel_evidence` optional, as in the brief.** Without it, Keel reports "draft/pending, reason unknown" for these.
  Pro: nothing custom on the client site. Con: weaker Investigate demo.
- **B. Plan to build `keel_evidence` in the demo** (brief §9 already describes it: log each submission attempt and its
  error). Pro: all five states distinguishable on the demo site, and its effect can be measured (brief §14). Con: a custom
  Frappe app to build and maintain; must be clearly labelled as installed on the client site.
- **Recommendation: A now; revisit B in the Phase 2 proposal**, since its stage is later than Phase 1 and the brief already
  covers it as optional. Update the brief §9 table wording for "Technical failure" to "not recorded natively (stage 1)".
  Cost: none now. Security: none now (B would add code on the client site). Maintenance: B adds an app. Amrita decides.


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
