# Pending decisions

This file lists decisions waiting for Amrita's approval. Each item gives the problem, the options with pros and cons, a recommendation, and the
cost, security and maintenance impact. Nothing here is applied until it is approved. When an item is approved, it moves to an ADR in
[adr/](adr/) or becomes a task, and is removed from this file.

**Open items:**

### D-18 · Brief errata found in stage 1 (found 2026-11-29)
**Problem.** Some brief statements are contradicted by stage-1 evidence. None changes the architecture or §19, so these are
errata, handled like D-12 (recorded in [architecture-review.md](architecture-review.md); the brief stays unchanged):
1. §9 evidence table, "Technical failure → Error Log entry linked to the document": not recorded (row 14). Already covered by ADR 0006.
2. §9 expected outcome "invalid amount (zero, negative) → rejected": negative yes, **zero is accepted** and can be approved (row 22).
3. "No write path" for the read-only inspection role: true for configuration only; the role can add comments, ToDo
   assignments and likes (row 21). Claims must say "no configuration write path".
4. §3 "Segregation of duties … possibly native": native only inside `apply_workflow`; a plain submit skips it (row 6, D-15).
- **Recommendation:** add these four as an "Errata from stage 1" list in architecture-review.md, and let Phase 2 scenario
  expectations follow the evidence. Cost, security, maintenance: none. Amrita decides.

Resolved 2026-11-29: D-17 → option B. The aligned Harrison is built by the Phase 2 config engine from a case-001 spec,
then $5,000 is re-planted; until then an audit of live also reports the structure differences. Goes into the Phase 2 proposal.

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
