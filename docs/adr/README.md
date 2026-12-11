# Architecture Decision Records

This folder holds approved architecture decisions (workflow.md). An ADR is written only after Amrita approves the decision.
Proposals wait in [../pending-decisions.md](../pending-decisions.md).

- File name: `NNNN-short-title.md`, numbered in order and never renumbered. Copy [0000-template.md](0000-template.md).
- Status is one of `accepted`, `superseded by NNNN` or `deprecated`. Never edit an accepted ADR, except to change its status.
- An ADR that changes a brief §19 row names that row (for example "amends #73"). From then on it overrides the brief
  for that row ([0001](0001-baseline-brief-section-19.md)).

## Index
| ADR | Title | Rows |
|---|---|---|
| [0001](0001-baseline-brief-section-19.md) | Adopt brief §19 rows 1–81 as the baseline | #1–#81 |
| [0002](0002-historical-transactions-regression.md) | Changed-rule historical transactions are never regression examples | amends #49 |
| [0003](0003-promotion-token-binds-fingerprint.md) | Promotion token binds the fingerprint; recheck before claim | amends #73 |
| [0004](0004-repair-claim-wording.md) | What the requirements hash proves about repairs | amends #2 claim |
| [0005](0005-slice-1-includes-extraction-and-eval.md) | Slice 1 includes the first extraction call and a small eval | §18 stage 4 |
| [0006](0006-keel-evidence-built-for-demo.md) | keel_evidence is built for the demo and also records technical failures | amends #68 |
| [0007](0007-case-001-documents-written-by-claude.md) | The case-001 Harrison document set is written by Claude, labelled as such | amends workflow.md, ADR 0005 item 3 |
| [0008](0008-user-permissions-read-only.md) | Keel reads and reports User Permission records, never writes them (D-05) | narrows §6 managed scope |
| [0009](0009-phase-2-dependencies-and-spec-format.md) | Phase 2 dependencies: YAML specs (safe_load), Alembic, pydantic-settings | none |
| [0010](0010-phase-2-apply-approval-and-operations-log.md) | Phase 2 apply: approval record, managed-field snapshots, test databases | none |
| [0011](0011-phase-2-permission-writes-revise-and-undo.md) | Permission manager only (add/update, remove for undo), revise_budget, undo rules | none |
| [0012](0012-empty-site-setup-plan.md) | Empty-site build: setup-wizard plan first (rule R5); optional `organization.timezone` | none |

## Approved on 2026-11-24, no ADR written yet
Amrita approved these decisions (D-06, D-08; D-05 is now [ADR 0008](0008-user-permissions-read-only.md)). Each gets an ADR before the stage it affects starts. Until then,
this list is where they are recorded.
- **D-06 (before stage 3):** a live backup is taken by one dedicated helper on the live host that runs **one fixed
  command** (back up site X to a fixed directory). It runs outside MCP, is invoked by the worker under the audit token, and every call is written to
  the audit log. Locally it uses the Docker socket. That is stated plainly in the setup guide and README. On AWS it is one SSM
  document limited to that command. If stage 1 finds a narrow-credential ERPNext backup path, re-decide.
- **D-08 (before stage 3):** tokens never enter model context. Graph code keeps token ids in run state and attaches
  the token to the tool call. Tool schemas shown to the model have no token field. A contract test asserts that no prompt
  or trace contains a token string.
