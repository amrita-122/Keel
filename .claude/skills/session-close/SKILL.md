---
name: session-close
description: End-of-session update for Keel — rewrite docs/status.md (30 lines or fewer) and update task states in docs/tasks.md from what actually happened this session. Run only when Amrita asks.
disable-model-invocation: true
---

Close the session.

1. Update `docs/tasks.md`: set each task's status only from evidence in this session (commands run and their
   output, files created, Amrita's confirmations). Record actual test results next to the task. Do not mark a
   manual task done unless Amrita said so.
2. Rewrite `docs/status.md` from scratch in 30 lines or fewer: date, current phase and its approval state,
   built vs verified, waiting on Amrita, blockers, next action. Link to other docs instead of copying their
   content, because one fact lives in one file.
3. If this session raised a decision, check that it is in `docs/pending-decisions.md`. If it raised an out-of-v1 idea, check
   that it is in `docs/later.md`.
4. Show Amrita the diff of both files and stop. Do not commit.
