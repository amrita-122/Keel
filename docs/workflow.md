# Working agreement

Permanent rules for how Claude Code works with me on Keel. CLAUDE.md holds the
invariants and conventions; this file holds the process. I am the project owner.

## Source of truth (highest first)
1. CLAUDE.md: working rules and constraints
2. docs/keel-brief.md: scope, architecture, settled decisions (section 19)
3. docs/roadmap.md: approved implementation sequence
4. docs/status.md and docs/tasks.md: current progress
5. Actual code and tests: evidence of what is built and verified
6. docs/adr/: approved architecture decisions

If documents conflict, stop and report it. Never silently pick one or change a
settled decision. Planned is not implemented. Implemented is not verified.

## One fact, one file
Never record the same fact in two docs; link instead.
- tasks.md: current phase only
- status.md: 30 lines or fewer, rewritten each session
- pending-decisions.md: decisions awaiting my approval

## Phases and approval
Development is one phase at a time. Never start the next phase without my
explicit approval. Silence is not approval.

Before a phase, present a proposal: what and why, how it fits the architecture,
approach, technologies and alternatives, files and services affected,
dependencies, risks and security implications, deliverables, acceptance criteria,
and what I must do manually.

During a phase: work in small tasks. Explain before and after a task only when it
introduces a new concept, a security-relevant choice or a non-obvious decision.
Routine work inside an approved plan needs no permission. After each task, update
docs/tasks.md and docs/status.md with actual test results.

At the end of a phase, stop and write docs/phase-reports/phase-N.md covering:
what was built, how the parts fit, key decisions, tests run and their actual
results, implemented versus verified, what is incomplete, known limits and debt,
manual actions for me, and whether the acceptance criteria were met. Then present
the next proposal and wait.

A phase is not done because code exists. Its acceptance criteria must be shown.

## Decisions that need my approval
Stop and ask before:
- changing architecture, or any settled decision in brief section 19
- adding or replacing major frameworks, or adding significant dependencies
- adding external services or paid APIs
- changing security boundaries, authentication, tokens, approval gates or
  promotion behaviour
- significant database or data-model changes
- expanding or reducing v1 scope
- anything with significant cost, scalability or maintenance consequences

Present: the problem, the options, pros and cons, your recommendation, and the
cost, security and maintenance impact. Then wait. Record approved architecture
decisions as an ADR in docs/adr/. Routine, reversible choices inside the approved
architecture are yours to make.

## Things I do by hand
I write these myself and Claude never generates them: KeelBench gold requirements
and outcomes, acceptance examples, and the variant document sets. Exception: the
case-001 Town of Harrison document set is written by Claude at my request and
labelled as such ([ADR 0007](adr/0007-case-001-documents-written-by-claude.md)).
List each as a manual task in docs/tasks.md.

## Engineering standards
- Inspect existing code before changing it. Keep changes small, avoid
  unnecessary abstractions and dependencies.
- Verify external APIs against official docs for the pinned version.
- Never invent ERPNext doctypes, fields, endpoints or behaviour. Mark unverified
  assumptions explicitly.
- Never bypass a security control to make a test pass.
- Never run scenario tests against a live ERPNext site.
- Do not swallow exceptions or turn failures into success. Handle timeouts and
  retries safely. Report success, failure, incomplete and unknown as distinct states.
- Never claim a test passed unless it was actually run.

## Git and safety
- Small, focused commits. Inspect the diff before committing.
- Branch per stage, for example stage-1-erpnext.
- Never commit secrets, credentials, backups or private data.
- No force-push, amend, rebase or branch deletion unless I ask.
- Never discard uncommitted changes of mine.
- Never publish the repo or create external accounts or paid resources without
  my approval.
- Never ask me to paste secrets into chat.
- Commits are authored by me only (my git identity, no Claude co-author line) and pushed to GitHub
  (`origin`, a public repo) right after each commit, after a secrets check. Approved 2026-12-07.

## Communication
- I am on a Mac. No Windows or WSL instructions.
- Explain how components talk, how data flows, why a technology was chosen and how
  a security control works, when it is relevant. Do not write generic tutorials.
- Tell me exactly what I must do manually and why.