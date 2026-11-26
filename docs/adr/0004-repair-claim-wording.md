# 0004: What the requirements hash proves about repairs (claim wording)

- Status: accepted
- Date: 2026-11-24
- Approved by: Amrita (D-09)
- Brief rows affected: amends the claim in #2 (and the matching sentence in brief §6/§11). The control itself is unchanged
- Source: [architecture-review A-08](../architecture-review.md#security-and-token-gaps)

## Context
#2 says "Repairs can never silently change what the client asked for." The requirements hash proves that the
*approved requirements record* is unchanged. It does not prove that the implementation still realises those
requirements. A repair can widen a Role Permission or add a transition that no generated scenario or acceptance
example exercises. The claim was stronger than the planned tests prove (CLAUDE.md: every claim must be backed by a test).

## Decision
1. **Wording, effective now.** README, reports and docs use: "Repairs cannot change the approved requirements
   (requirements hash checked before every apply and promotion). Repair diffs are limited to the failing rule's
   implementation objects and are re-verified by the full scenario and acceptance suite." Until the stage-6
   check below exists and is tested, only the first sentence may be claimed.
2. **Code check, a stage-6 task** (roadmap Phase 5). A repair's implementation diff may touch only the objects on the
   failing rule's traceability chain (#80). Any other object sends the run back to gate 1 with the proposed diff.
   Red-team case: a repair that attempts an unrelated permission change is refused or escalated.

## Options considered
- Reword now and scope repairs in code at stage 6 (chosen).
- Reword only: honest, but leaves the gap open.
- Keep the claim: not backed by a test.

## Consequences
No cost. Security improves once the stage-6 check exists. The test ids are assigned in stage 6, and the second sentence of the claim
links them (CLAUDE.md wording rule).
