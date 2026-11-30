# 0006: keel_evidence is built for the demo and also records technical failures

- Status: accepted
- Date: 2026-11-29
- Approved by: Amrita (D-16, option B)
- Brief rows affected: #68 (amends: scope and cut order); brief §9 evidence table, "Technical failure" row (erratum)
- Source: stage1-findings row 14, evidence `erp/stage1/evidence/P14.json` (`probes/test_p13_p14_evidence.py`)

## Context
Stage 1 tested what ERPNext 16.53.0 / Frappe 16.55.1 stores for the five evidence states. Never submitted, awaiting
approval and rejected can be told apart from stored data. Budget-blocked is identical to awaiting approval, and a
technical failure (HTTP 500 from a transition condition that raises) is identical to never submitted: no Version, no
Workflow comment, no Error Log row. Brief §9 assumed a technical failure leaves an Error Log entry linked to the
document; for this failure it does not. Only one kind of technical failure was tested.

Brief #68 already makes `keel_evidence` an optional, opt-in app installed in the demo, recording submission attempts and
their validation errors. architecture-review.md A-20 listed it among the most deferrable pieces in the cut order.

## Decision
`keel_evidence` is built and installed on the demo client site; it is no longer a cut-order candidate. Its log records
every submission or workflow-action attempt on the managed doctypes that does not succeed, with the error class and
message, **including unhandled exceptions** (technical failures), not only validation errors. Everything else in #68
stays: opt-in for a real client, Keel never installs it and never writes through it, Keel's credentials cannot install
apps, and without it Keel reports those two states as unknown. It is built before Investigate (brief §18 stage 8,
roadmap phase 6); the exact stage is set in that phase's proposal.

## Options considered
- **A. Keep it optional and deferrable.** Pro: no custom code on the client site. Con: Investigate can confirm only
  3 of 5 states, which weakens the Investigate demo and the with/without comparison in brief §14.
- **B. Build it for the demo (chosen).** Pro: all five states distinguishable on the demo site; its contribution can be
  measured with and without it. Con: a custom Frappe app to build and keep working with each ERPNext upgrade.

## Consequences
- **Unverified, must be probed before building:** whether an app can persist a log row for a failed request. Frappe
  rolls back the request transaction on an exception, so a row written in the same transaction would be lost; the app
  needs a write that survives the rollback (separate commit or connection, or an exception hook). Prove it with a
  scratch-clone test before any design around it.
- Security: the app writes only its own log doctype, from inside ERPNext. It must never log secrets or full request
  bodies; contract tests check that Keel's credentials cannot install apps or write to the log.
- Maintenance: one small GPL Frappe app, pinned to the ERPNext version and re-tested on upgrade.
- Tests: Investigate and monitoring cases are run with and without the app (brief §14); the stage-1 probe P14 is the
  "without" baseline.
