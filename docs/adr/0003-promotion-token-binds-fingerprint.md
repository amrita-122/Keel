# 0003: Promotion token binds the source-state fingerprint; recheck before claim

- Status: accepted
- Date: 2026-11-24
- Approved by: Amrita (D-07)
- Brief rows affected: amends #73 (and the promotion-token fields in brief §7)
- Source: [architecture-review A-06](../architecture-review.md#security-and-token-gaps)

## Context
The promotion token names the client, live site, plan_hash and requirements_hash. The plan hash is the canonical
form of the desired changes, so it is the same before and after a fresh clone. If live changes after gate 2
(for example a Server Script is added), the run returns to `prepare_scratch` and re-verifies with the same plan
hash. A still-unclaimed token from the first gate 2 would then match, and promotion would proceed under conditions
no human saw. The order of "claim token" and "recheck fingerprint" was also unspecified. If the claim comes first, a failed recheck
burns the token.

## Decision
1. The promotion token carries `fingerprint_hash`: the hash of the source-state fingerprint (brief §6, #63, #72)
   that the plan was verified under and that the human saw at gate 2.
2. Every gate 2 issues a new token. A return to `prepare_scratch` means a new gate 2 and a new token.
3. `promote_verified_plan` runs these steps in this order: verify signature, aud and expiry → verify that the plan hash equals the
   verified plan → recompute the live fingerprint and require it to equal the token's `fingerprint_hash` → atomically
   claim the token (`jti`) → acquire the per-client promotion lock and continue the consistency window
   (brief §8). A fingerprint mismatch rejects the call **without** claiming the token.

## Options considered
- Bind the fingerprint and claim after the recheck (chosen): a plan approved under one live state can never run under another.
- Keep the fields and invalidate outstanding tokens on return to `prepare_scratch`: relies on graph code
  remembering to invalidate. The server cannot check it by itself.
- No change: leaves the replay window open.

## Consequences
Security improves. One more token field. Stage-3 negative tests to add: (a) a token whose `fingerprint_hash` differs
from live is rejected; (b) after that rejection the token is still unclaimed; (c) a token issued before a
return to `prepare_scratch` is rejected after re-verification. No cost.
