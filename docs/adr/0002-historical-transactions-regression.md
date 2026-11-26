# 0002: Changed-rule historical transactions are never regression examples

- Status: accepted
- Date: 2026-11-24
- Approved by: Amrita (D-04)
- Brief rows affected: amends #49; #62 governs
- Source: [architecture-review A-01](../architecture-review.md#contradictions-between-sections)

## Context
#49 says recent real transactions are "recalculated against the new rules, shown at gate 1 and kept as
regression scenarios". Brief §8 and #62 say a historical transaction whose rule the run changes is
never used as a regression example. It appears only in the counterfactual comparison. Taken literally,
#49 builds a regression suite that fails against outcomes recorded under the old policy.

## Decision
#62 governs. #49 now reads: "Impact analysis shows affected objects, open documents, and recent
real transactions recalculated against the new rules at gate 1 (counterfactual, informational). Only
transactions on rules the change does **not** touch become sanitized regression copies on scratch (#62)."

## Options considered
- #62 governs (chosen): later, more specific, and it has a test.
- #49 governs: regression tests would encode the old policy for exactly the rules being changed.
- Leave both: a stage-7 implementer has to guess.

## Consequences
No cost or security change. Test that proves it (from #62): a changed-rule transaction never appears as a
regression example, and originals are unchanged after a run. This test is part of stage 7 (roadmap Phase 6).
