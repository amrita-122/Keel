# 0011: Phase 2 permission writes, revise_budget and undo

- Status: accepted
- Date: 2026-12-07
- Approved by: Amrita (step 2.5b plan, approved 2026-12-07; the `remove` change below was found during the step and is reported in the step summary)
- Brief rows affected: none in §19 (implements §8 "Safe apply and undo" for scratch sites)
- Source: step 2.5b; scratch probes in [stage1-findings.md](../stage1-findings.md) gotchas (2026-12-07)

## Context
Real specs carry role permissions, and changes to submitted budgets. A raw Custom DocPerm insert removes every other
role's access to the doctype (`model/meta.py:637-650`). A submitted Budget's amount can only change through
`revise_budget`. Undo needs a rule for operations that cannot be reversed.

## Decision
- Permission rows are written only through Frappe's permission manager: `add` and `update`, and `remove` only for
  undoing a row Keel added. `reset` is never allowed. ErpClient refuses every raw Custom DocPerm write.
- `update` ignores `if_owner`, so a role with more than one row at a level goes to needs_human.
- Changes to a submitted budget's fields that are not allow-on-submit go through `revise_budget`: revise, then
  update the draft, then submit, each step compare-and-set. An interrupted revise resumes from the site's state.
- Undo checks every operation first and refuses the whole run, writing nothing, if any cannot be reversed:
  - a DocType create;
  - a create of a submitted document;
  - a `revise_budget` change;
  - a Workflow change that would strand documents.
- Undo reverses the operations in reverse order, with compare-and-set against the `modified` recorded after apply.
  A record changed since then becomes `undo_conflict`, and the run needs a human.

## Options considered
- Undo of an added permission row:
  - set its flags to 0 (the plan's first choice). Refused: the role then cannot be deleted (LinkExistsError).
  - `remove` (chosen).
- Undo strictness:
  - accept a record whose managed fields still equal the after-state. This would also accept another person's edit
    to unmanaged fields.
  - exact `modified` (chosen). Consequence: undoing an older run after a newer run changed the same record is an
    undo_conflict.

## Consequences
- Undo cannot restore a doctype's standard permissions. Its custom rows stay: they are copies, so access is the
  same, but later ERPNext changes to those standard permissions no longer apply to it.
- Undo the newest run first. An older run whose records a newer run changed needs a human.
- `permission_manager` calls take no `modified`, so a change made between Keel's read and the write is not seen.
  The race window is one round trip.
- If an earlier write in the same run customised the doctype, a planned standard row is checked only on the flags
  being changed.
- Tests:
  - `tests/unit/keel_config/test_apply_procedures.py`;
  - `tests/unit/keel_erpnext/test_client.py` (raw Custom DocPerm and `reset` refused);
  - `tests/integration/test_apply_scratch.py` (permission write and undo on scratch, revise on the clone, DocType
    create, undo_conflict).
