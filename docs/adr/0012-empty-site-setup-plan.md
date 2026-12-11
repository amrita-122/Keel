# 0012: Empty-site build: a setup-only plan first, and `organization.timezone` in the spec

- Status: accepted (step 2.6 is in the approved Phase 2 plan, step 6). **The spec field is new: Amrita to confirm.**
- Date: 2026-12-07
- Approved by: Amrita (Phase 2 plan, 2026-12-02); the `timezone` field is Claude's choice, flagged for review
- Brief rows affected: none in §19 (implements §18 stage 2 "the spec builds an empty site")
- Source: stage-1 row 8 (P08); Frappe 16.55.1 / ERPNext 16.53.0 source on the scratch bench, read 2026-12-07

## Context
An empty site has no Company and `setup_complete = 0`. The setup wizard (`setup_complete`) creates System Settings,
the Company with its chart, the root and "Main" cost centres and one fiscal year in one call (P08). A plan made
against the empty site is wrong for everything the wizard creates. For example, it plans to create fiscal year 2026,
and apply then sees that a record has appeared and stops with a conflict. The wizard requires a time zone
(System Settings `time_zone` is mandatory). Without one, Frappe falls back to "Asia/Kolkata" in date handling
(`utils/data.py:389-391`). The spec had no time zone.

## Decision
- Plan rule **R5** (`keel_erpnext.rules.check_setup`): if the plan creates the Company and the site's
  `setup_complete` is 0, the plan contains only the Company create, made `via` the setup wizard with answers taken
  from the spec. A note says to plan again after applying. Building an empty site therefore takes two plan/apply
  rounds under one approval (same requirements hash): setup, then everything else.
- `keel_erpnext.writes.setup_site`: reads `setup_complete = 0` just before the call (the wizard takes no
  `modified`), then reads back the Company, the fiscal year and System Settings. Frappe also replies "ok" when setup
  is already complete or another call holds its lock, so "ok" alone is never treated as success. Resuming after an
  unknown outcome, a completed setup whose values match counts as done; other values → needs_human.
- No `email` is sent, so the wizard creates no User (`setup_wizard.py:316-319`; confirmed on the site: only
  Administrator and Guest). Language is fixed to English (Claude's choice).
- Undo refuses a setup operation (drop the scratch site instead). Apply refuses a plain Company insert on a site
  whose setup is not complete.
- The spec gets an optional `organization.timezone` (IANA name). It is required only for an empty-site build. If it
  is missing there, the plan is blocked with a `spec_gap`. Because it is part of `requirements`, every spec's
  requirements hash changes once (the canonical form now carries `timezone: null`), so earlier approvals no longer
  match. They are test approvals only, because M5a is not written yet.

## Options considered
- **Setup-only plan, then plan again (chosen).** Each plan is computed against the site it is applied to. Costs one
  extra plan/apply round.
- **One plan that predicts what the wizard will create.** That would mean modelling the wizard's chart, cost
  centres and fiscal year in Keel: assumed behaviour, which CLAUDE.md forbids.
- **Plain `POST Company` without the wizard.** Leaves `setup_complete = 0` and System Settings unset (P08 shows the
  insert works, but the site stays "not set up").
- **Time zone as a mapping constant (America/Toronto).** It would be wrong for any client elsewhere, and silently so.

## Consequences
- Tests: `tests/unit/keel_config/test_empty_site.py` (R5, conflict, wizard "ok" with nothing done, lost
  response, tampered log row, undo refused); `tests/integration/test_empty_site_build.py` on a new empty site
  (acceptance criteria 1–3, and the `net_total` routing scenario).
- Limit: the Fund accounting dimension's custom fields are added by a background job (`accounting_dimension.py:116-121`,
  queue `long`), so right after apply they may not exist yet. Keel reads back only the Accounting Dimension record.
