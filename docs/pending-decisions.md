# Pending decisions

This file lists decisions waiting for Amrita's approval. Each item gives the problem, the options with pros and cons, a recommendation, and the
cost, security and maintenance impact. Nothing here is applied until it is approved. When an item is approved, it moves to an ADR in
[adr/](adr/) or becomes a task, and is removed from this file.

**Open items:**

### D-15 · Approvers can approve their own POs, and a plain submit skips approval (found 2026-11-29)
**Problem.** Evidence P06 (stage1-findings row 6), on a fresh clone of live:
1. `allow_self_approval = 1` on every live transition, and the approvers also hold Purchase User (config log row 42, Claude's
   change), so dept.head can create and approve their own PO below 5000, and finance their own at or above 5000.
2. Any Harrison user can submit a Draft or Pending PO directly over REST and it becomes **Approved** with no approver, at any
   amount. Only a Version row shows it. Budget Stop still applies. No native setting closes this.

Options for (1), the live setting:
- **A. Set `allow_self_approval = 0` on the four Approve/Reject transitions on live** (keep 1 on Submit for Approval, or nobody
  can submit; P06). Pro: native, one field, tested on a clone. Con: loses a natural Keel finding.
- **B. Keep it as a real defect** for Keel's audit to find (brief §3: no self-approval is a requirement). Con: Slice 1 is one
  planted mismatch, so the demo must explain extras, as with D-14.
- **Recommendation: B until M3.** Your approval matrix decides whether self-approval is forbidden; then Keel proposes the
  change and proves it on a clone, which is the product's job. If you prefer a clean live site now, A is safe.

For (2): no live change proposed. Removing submit permission from Purchase User would stop the requester but not the
approvers (they need submit for `apply_workflow`; unverified whether a role-permission-only fix keeps routing working).
Brief §3 already says Keel "detects violations but cannot prevent them" here. **Recommendation:** add a Keel audit check
(stage 2 or later): submitted POs whose Version shows `docstatus 0 → 1` without a matching Workflow comment, and approved
POs whose total changed after approval. No scope or architecture change. Any enforcement code would need a separate
decision (custom Frappe code on the client site).

Cost: none. Security: (2) is a real control gap in ERPNext v16 for any Keel client. Maintenance: none. Amrita decides.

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
