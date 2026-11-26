# Roadmap

This is the approved implementation sequence, derived from brief §18. Stage numbers are the brief's. Each stage's
"done when" is defined in brief §18 and is not repeated here. The cut order and never-cut list are also in §18.
A phase starts only after explicit approval of its proposal ([workflow.md](workflow.md)).

| Phase | Brief stage(s) | Goal | Done when |
|---|---|---|---|
| 0 | — | Planning docs, architecture and fit review | [session-0-report.md](session-0-report.md) approved |
| 1 | 1 | ERPNext v16 by hand. Answer the stage-1 checklist. **Go/no-go gate:** if ERPNext cannot support the rules or expose the evidence, the use case is redesigned before any agent code | brief §18 stage 1, and every row of [stage1-findings.md](stage1-findings.md) answered |
| 2 | 2 | Config engine: mapping, plan, diff, operations log, compare-and-set (no LLM) | brief §18 stage 2 |
| 3 | 3 | One MCP process with three tool groups, four Ed25519 tokens, short-lived test users | brief §18 stage 3 |
| **4** | **4** | **Scenarios, then Slice 1: the first demoable milestone** (below) | brief §18 stage 4 |
| 5 | 5, 6 | LangGraph with dashboard gates and Langfuse; then repair loop and knowledge RAG. Stage 6 includes the repair-scope check from [ADR 0004](adr/0004-repair-claim-wording.md) | brief §18 stages 5 and 6 |
| 6 | 7, 8 | Change mode; then nightly drift check and Investigate | brief §18 stages 7 and 8 |
| 7 | 9 | Grow KeelBench, monitoring pages, caching | brief §18 stage 9 |
| 8 | 10 | AWS with Terraform | brief §18 stage 10 |

Why this grouping: early stages each change the ground truth for the next (stage 1 can invalidate the design, and
stage 3's tokens are the security boundary), so each gets its own approval. From stage 5 on, the paired stages
build on one another inside a single subsystem.

## Milestone: Slice 1 (Phase 4, brief stage 4)
The first demo, and the first thing to show on the resume as "in progress". Scope is brief §18 stage 4 plus #76:
- the Harrison site hand-built in Phase 1, with one planted mismatch (the workflow threshold is $5,000, the approval
  matrix says $2,500);
- Keel reads the small document set, inspects live, reports the mismatch with evidence, and proves on a clone that
  it changes behaviour;
- both gates as CLI prompts; the fix verified on scratch with three scenarios plus the acceptance examples;
  promoted; post-check; short report; the traceability chain stored (#80);
- no receipt, invoice or payment documents (#76);
- **from [ADR 0005](adr/0005-slice-1-includes-extraction-and-eval.md):** requirement extraction through the Anthropic SDK with
  structured output (the first LLM call), recorded-response fixtures in CI, an extraction eval of 3–5 cases scored
  field by field against Amrita's hand-written gold, and per-run token and dollar logging to Postgres. Langfuse stays in Phase 5.

Slice 1 also needs Amrita's hand-written inputs, tasks M3–M8 in [tasks.md](tasks.md).

Demo wording limits for Slice 1: the gates are not authenticated until stage 5 (architecture-review A-24), and
the README uses "verified against approved requirements and acceptance examples" (CLAUDE.md).

## Future phases
Phases 5–8 stay at roadmap level. Each gets a proposal and a task breakdown only when the previous phase's
report is accepted.
