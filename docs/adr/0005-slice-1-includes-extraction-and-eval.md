# 0005: Slice 1 includes the first LLM extraction call and a small extraction eval

- Status: accepted
- Date: 2026-11-24
- Approved by: Amrita (D-10)
- Brief rows affected: amends the content of brief §18 stage 4 (Slice 1). Consistent with #15, #25, #40 and #56
- Source: [architecture-review A-16 and Part B verdict](../architecture-review.md#verdict-j)

## Context
Brief §18 stage 4 says "Keel reads the small document set", while tracing starts "from the first LLM call in stage 5"
(§13, #25). The brief never says whether Slice 1 uses the model. If it does not, the first demo of an AI agent
contains no AI, and the first AI metric would arrive at stage 9.

## Decision
Slice 1 explicitly includes:
1. **Requirement extraction with the model.** Code parses recognised columns. The Anthropic SDK with structured output
   maps unfamiliar headings and interprets the policy text into the Pydantic requirements layer with provenance
   and `open_questions` (brief §6 rules for the model's part). The prompt is a versioned file.
2. **Recorded-response fixtures** for CI (#40). Live calls happen only in the eval run.
3. **An extraction eval of 3–5 cases**: case 001 plus 2–4 variant document sets, all written by Amrita, with
   hand-written gold requirements (#56). Scored field by field on normalized values (brief §14). Reported per case
   with the case count, as early development evidence, never as accuracy.
4. **Per-run token and dollar logging** to Keel's Postgres (brief §12 reporting). Langfuse stays at stage 5 (#25).

## Options considered
- (a) as above (chosen): no new component, and it brings forward pieces the brief already has.
- (b) also bring Langfuse into stage 4: adds an external service earlier for little gain.
- (c) keep Slice 1 code-only: the weakest portfolio signal stays weak for longest.

## Consequences
- Cost: a small number of real API calls during Phase 4, under the account's monthly spend limit. Measured, not estimated.
- Manual work: Amrita writes the variant document sets and gold for all eval cases before Phase 4
  (tasks M3, M5, M7, M8). Gold is written after Phase 2 fixes the requirements schema, so it never needs
  converting. The model never writes or edits gold.
- The Anthropic API key is needed from Phase 4 (setup-guide).
- The gate-1 review in Slice 1 shows the extracted requirements with their provenance. This is still a CLI gate (A-24).
