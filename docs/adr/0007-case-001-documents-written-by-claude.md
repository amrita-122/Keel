# 0007: The case-001 Harrison document set is written by Claude, labelled as such

- Status: accepted
- Date: 2026-11-29
- Approved by: Amrita (chat, 2026-11-29: "you write the M3", then chose "Claude writes it, rule changed")
- Brief rows affected: none in §19. Amends [workflow.md](../workflow.md) "Things I do by hand" and
  [ADR 0005](0005-slice-1-includes-extraction-and-eval.md) item 3 ("all written by Amrita") for case 001's documents only
- Source: tasks.md M3

## Context
workflow.md listed the Town of Harrison document set as something Claude never generates. The reasons: Keel's
extraction eval (ADR 0005) runs on these documents with a Claude model, the gold requirements (M5) and acceptance
examples (M4) are derived from them, and the README should not present model-written client documents as
hand-written. Amrita decided to have Claude write case 001's documents anyway, after these reasons were put to her.

## Decision
Claude writes `bench/cases/001/` documents (budget workbook, approval matrix workbook, procurement policy text).
Every place that cites them says they were written by Claude at Amrita's request. Everything else in the rule
stays: Amrita alone writes the acceptance examples (M4), all gold requirements and outcomes (M5, M8) and the
variant document sets (M7). Claude does not draft, edit or suggest content for those.

## Options considered
- **A. Amrita writes M3 (the previous rule).** Pro: independent input for the eval and a clean portfolio claim.
  Con: her time.
- **B. Claude writes M3, rule changed (chosen).** Pro: unblocks M6, S4 and Slice 1 sooner. Con: below.
- **C. Decide later.** Con: S4 and Slice 1 stay blocked.

## Consequences
- **Eval weight:** case 001's extraction score is weaker evidence, because a Claude model wrote the text a Claude model
  extracts from. Reports show case 001 separately from the variant cases and say why. The variant cases (M7, Amrita)
  carry the eval claim.
- **Gold independence:** M4 and M5 must come from Amrita's own reading of the documents, never from Claude's
  explanation of them.
- **Wording:** the README and reports say "case-001 documents written by Claude at the owner's request".
- The documents describe what the town's policy says. Where live Harrison differs from them beyond the planted
  $5,000 vs $2,500, the difference is listed for Amrita to decide (pending-decisions), not silently changed.
