# 0001: Adopt brief §19 rows 1–81 as the baseline architecture

- Status: accepted
- Date: 2026-11-24
- Approved by: Amrita (D-13)
- Brief rows affected: #1–#81 (baseline; no change)
- Source: [pending-decisions D-13](../session-0-report.md#2-architecture-and-fit-review), architecture review (session 0)

## Context
Brief §17 asks for "Architecture Decision Records in docs/adr/ for every row of section 19". The 81 rows are
already written in `docs/keel-brief.md` §19, each with its alternative and its cost. Writing 81 ADRs would
put every fact in two files and contradict the one-fact-one-file rule (workflow.md).

## Decision
The decisions in `docs/keel-brief.md` §19, rows 1–81, as frozen on 2026-11-22, are the accepted baseline.
#32 is replaced by #42, and the examples sheet in #31 is replaced by #43, exactly as the brief records. The brief stays
frozen and is not edited. A new ADR is written only when a row is amended, replaced or added. That ADR names
the row it changes, and from then on it overrides the brief for that row.

Errata noted in the session-0 review (architecture-review A-02, A-13) are not decisions. They stay in
[architecture-review.md](../architecture-review.md) and are not edited into the brief (D-12).

## Options considered
- One baseline ADR plus change ADRs (chosen): no duplication, and the brief stays the single source.
- 81 ADRs: a literal reading of §17. Duplicates the brief and costs time for no new information.
- ADRs only for technology choices: an arbitrary split, and the safety rows matter more.

## Consequences
To find the current decision for a row, read §19 and then check this index for ADRs that name that row.
Amendments so far: [0002](0002-historical-transactions-regression.md) (#49),
[0003](0003-promotion-token-binds-fingerprint.md) (#73),
[0004](0004-repair-claim-wording.md) (#2), [0005](0005-slice-1-includes-extraction-and-eval.md) (§18 stage 4, #15).
