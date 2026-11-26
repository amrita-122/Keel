---
name: phase-report
description: Draft docs/phase-reports/phase-N.md at the end of a Keel phase from tasks.md, status.md and actual test output. Run only when Amrita asks.
argument-hint: "<phase number>"
disable-model-invocation: true
---

Draft the end-of-phase report for phase $ARGUMENTS.

1. Read `docs/workflow.md` ("At the end of a phase") and use exactly the sections it lists, in that order.
2. Read `docs/tasks.md`, `docs/status.md`, `docs/roadmap.md` (this phase's row) and any ADRs accepted during
   the phase.
3. Tests: run the relevant commands now and paste the exact command and its actual output. If a command was not
   run or could not run, say so. Never write "passed" for a test you did not run in this session or that is not
   recorded with its output in tasks.md.
4. Keep "implemented" and "verified" in separate columns. Something verified must cite a test, scenario or evidence id.
5. For each acceptance criterion in the phase proposal, write met / not met / partly met, with the evidence.
6. List the manual actions waiting for Amrita, and anything that needs a decision. Decisions go to
   `docs/pending-decisions.md`, never into the report as if they were settled.
7. Follow the wording rules in CLAUDE.md. Do not invent numbers.
8. Write the file to `docs/phase-reports/phase-$ARGUMENTS.md`, show Amrita a short summary, and stop. Do not start
   the next phase.
