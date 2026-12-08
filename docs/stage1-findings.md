# Stage-1 findings

The output of stage 1 (brief §20). Each answer either confirms the design or becomes a decision in brief §19 via an ADR.
Every answer must cite its evidence: a probe script or scenario id, plus the ERPNext and Frappe versions it ran on.
Unverified answers stay **open**.

Environment the answers apply to (fill in during Phase 1): ERPNext `16.53.0` · Frappe `16.55.1` · frappe_docker tag `v4.2.0` ·
host `Apple M5, 24 GB, macOS 27.0` · image architecture `arm64, runs natively (no emulation)` · Docker memory limit `12.89 GiB reported by Docker (Amrita set 8 GB; not applied?)`.

## Checklist (brief §20, verbatim)

| # | Question | Answer | Evidence (script / scenario id) | Date | Status |
|---|---|---|---|---|---|
| 1 | How long a backup-restore clone takes, for an empty site and one with a few thousand transactions. | **~16–17 s either way at this size.** Same session (2026-11-29): config-only Harrison (1.08 MB gzipped SQL) 17.4 s; a scratch clone seeded with 2,000 Journal Entries + 1,000 Purchase Invoices (6,000 GL rows, 1.61 MB) 17.1 s and 16.5 s. Restore grew only 3.6 → 3.9 s; the fixed ~7 s empty-site step dominates. Earlier config-only run: 14.1 s. Larger sites not measured. Seeded on scratch only (`--from-scratch`), never live | `erp/stage1/clone_live_to_scratch.sh`, `config/seed_transactions.py`, `evidence/clone-big-clone-run1.json`, `-run2.json`, `clone-harrison-clone.json` | 2026-11-29 | answered |
| 2 | What v16 records when a submission is blocked by a budget Stop or a validation error (Error Log, draft, nothing). | **Nothing is stored.** Approving a PO over a Stop budget returns HTTP 417 `BudgetError` to the caller only. The PO stays Pending, docstatus 0; 0 Error Log rows and 0 Workflow comments are added. Validation-error case not separately tested | `erp/stage1/probes/test_p10_budget.py`, `evidence/P10.json` | 2026-11-29 | answered (budget case) |
| 3 | Whether a save is rejected when the document's modified is stale. | **Yes, if the client sends `modified`.** PUT `/api/resource/<doctype>/<name>` with a stale `modified` is rejected with HTTP 417 `TimestampMismatchError` and nothing changes. Without `modified` the PUT is accepted (last write wins). Re-checked on **Workflow** and a **submitted Budget** (allow-on-submit field): same behaviour | `erp/stage1/probes/test_p03_stale_modified.py`, `evidence/P03.json`; `erp/stage1/probes/test_p17_concurrent_edit.py`, `evidence/P17.json` | 2026-11-29 | answered |
| 4 | Whether a Budget can be set against an accounting dimension (fund), or only cost centre and project. | **Yes.** A Budget with `budget_against = "Fund"` submits (although DocField options list only Cost Center and Project) and annual Stop is enforced on a Journal Entry line with that fund and on a PO whose **item row** has the fund. Over REST the PO header `fund` is not copied to item rows, so a header-only fund PO is not checked | `erp/stage1/probes/test_p10_budget.py`, `evidence/P10.json` | 2026-11-29 | answered |
| 5 | Whether the fund dimension can be mandatory on every GL entry. | **Yes for GL entries.** Accounting Dimension `Fund` → `dimension_defaults` row with `mandatory_for_pl = 1` rejects a Journal Entry without a fund (`Accounting Dimension Fund is required for 'Profit and Loss' account …`). A PO without a fund is still accepted (no GL entry). Live has no default row, so it is not mandatory today | `erp/stage1/probes/test_p10_budget.py`, `evidence/P10.json` | 2026-11-29 | answered |
| 6 | Whether a workflow transition can forbid self-approval. | **Only through `apply_workflow`.** `allow_self_approval = 0` on Approve/Reject makes `apply_workflow` (and bulk approval) refuse the PO's **creator** (`Self approval is not allowed`), even if someone else submitted it. The flag must stay 1 on Submit for Approval, or creators cannot submit. Live has 1 everywhere, so an approver can approve their own PO. **Not covered:** any user with PO submit permission (Purchase User = every Harrison user) can submit a Draft or Pending PO directly (`frappe.client.submit` or PUT `docstatus: 1`); ERPNext sets it to Approved with no approver, no tier check and no Workflow comment. An owner-approver can PUT `workflow_state: Approved` (Approved with docstatus 0). After approval, Accounts Manager can raise the amount via Update Items with no re-approval. Administrator always passes (source). See D-15 | `erp/stage1/probes/test_p06_self_approval.py`, `evidence/P06.json`; Frappe 16.55.1 `model/workflow.py:252,307,449` | 2026-11-29 | answered |
| 7 | Whether Track Changes can be switched on for Budget and Workflow so version history exists. | **On by default for Workflow and Budget** (`track_changes = 1` in v16); every edit writes a Version row, including allow-on-submit edits of a submitted Budget. Cost Center and the custom Fund doctype have it off; a Property Setter `track_changes = 1` (Customize Form) turns it on. Changes made with `frappe.db.set_value` bypass Version (e.g. inside `update_cost_center`) | `erp/stage1/probes/test_p07_track_changes.py`, `evidence/P07.json` | 2026-11-29 | answered |
| 8 | Whether company setup for a new client site can be automated over the API. | **Yes.** On an empty ERPNext site (25 s to create), Administrator POSTs the wizard's own whitelisted `frappe.desk.page.setup_wizard.setup_wizard.setup_complete` with the wizard answers; one call (4.7 s) creates System Settings, the Company with its chart (100 accounts, Standard with Numbers), 2 cost centres and FY 2026. A second call returns ok and changes nothing. More companies: POST `/api/resource/Company` (chart and cost centres created too) | `erp/stage1/new_empty_site.sh`, `erp/stage1/probes/test_p08_company_setup.py`, `evidence/P08.json` | 2026-11-29 | answered |
| 9 | Which approval shapes Workflow supports natively (amount conditions, parallel approvers). | **Amount conditions: yes.** Transition `condition` routes correctly: 3000 and 4999.99 → Purchase Manager only; 5000 (inclusive) and 6000 → Accounts Manager only; wrong tier gets 417 `Not a valid Workflow Action`. Parallel or multi-approver: no native support seen (one transition = one role). Not probed further | `erp/stage1/probes/test_p09_routing.py`, `evidence/P09.json` | 2026-11-29 | answered |
| 10 | At which stages a budget Stop applies (Material Request, Purchase Order, actual expense). | **All three, each with its own `applicable_on_*` checkbox.** PO approval blocked; MR blocked, counting committed POs ("collectively"); actual expense: Journal Entry 4000 against Accounting 3600 blocked, 3000 then 1000 more blocked. `action_if_…_on_po = Stop` alone does nothing while the checkbox is 0 (live before D-14) | `erp/stage1/probes/test_p10_budget.py`, `evidence/P10.json` | 2026-11-29 | answered |
| 11 | Whether the Frappe rename API works for Cost Center and other managed doctypes, and what it updates. | **Works, with gaps in the trail.** Cost Center: `erpnext.accounts.utils.update_cost_center` (needs Cost Center write; Purchase User gets 403) renames with force and updates Budget, PO items and posted GL Entries. It leaves an "Edit" comment but no Version row. Fund (`allow_rename = 1`) and Workflow rename through `frappe.model.rename_doc.update_document_title`; links follow, and PO routing still works after a Workflow rename (found by `document_type`). Budget refuses rename | `erp/stage1/probes/test_p11_rename.py`, `evidence/P11.json` | 2026-11-29 | answered |
| 12 | How to disable outgoing email and pause the scheduler on one site after a restore. | **Yes, per site.** Email: site config `mute_emails=1` (`frappe.are_emails_muted()`) plus DB default `suspend_email_queue=1` (checked in `email/queue.py` and `EmailQueue.can_send_now`). Scheduler: `bench --site X scheduler disable` (System Settings `enable_scheduler`, stored **in the DB**, so restore overwrites it and it must be set after) plus `scheduler pause` (site config `pause_scheduler`, survives a restore). On the clone, a `frappe.sendmail(now=True)` stayed `Not Sent` after `flush()`. Caveat: the clone also has no Email Account and no egress, so this run does not isolate the effect of the mute flag alone | `clone_live_to_scratch.sh` (hygiene step), `evidence/clone-harrison-clone.json`, mail probe 2026-11-29 | 2026-11-29 | answered |
| 13 | How workflow transitions are triggered over the API, and what happens to documents sitting in a state that is removed. | **Over REST:** `frappe.model.workflow.apply_workflow` (doc JSON + action) and `bulk_workflow_approval`; a plain submit or PUT can also move the state (row 6). Email-link actions not tested (email off). **Removed state:** the Workflow saves (200, no warning) while POs sit in that state. Those POs keep the old state, get no transitions, and every edit or submit fails with `<state> is not a valid Workflow State`, even for Administrator, until the state is restored | `erp/stage1/probes/test_p13_p14_evidence.py`, `evidence/P13.json` | 2026-11-29 | answered |
| 14 | For each of the five evidence states (never submitted, awaiting approval, rejected by an approver, blocked by budget, technical failure), where ERPNext records it, and whether the states can be told apart. | **Three of five natively.** Never submitted = Draft, no Version, no Workflow comment. Awaiting approval = Pending, Version Draft→Pending, Workflow comment. Rejected = Rejected, Version and comment by the approver. **Budget-blocked is identical to awaiting approval**, and a **technical failure** (HTTP 500 from a failing transition condition) **is identical to never submitted**: 0 Error Log rows, nothing in the bench logs. Only the HTTP reply tells them apart. One kind of technical failure tested. See [ADR 0006](adr/0006-keel-evidence-built-for-demo.md) | `erp/stage1/probes/test_p13_p14_evidence.py`, `evidence/P14.json` | 2026-11-29 | answered |
| 15 | Whether budget checks can apply at Material Request and Purchase Order stage, and whether budgets can be set per fund. | **Yes at MR and PO, when `applicable_on_material_request` / `applicable_on_purchase_order` are on.** Source rule (`budget.py:175`): MR requires PO and actual also on, and PO requires actual. Per fund: yes, see row 4 | `erp/stage1/probes/test_p10_budget.py`, `evidence/P10.json` | 2026-11-29 | answered |
| 16 | Whether temporary delegation of approval authority exists natively. | **No.** No doctype or field for delegation, substitutes or out-of-office approvers in Frappe 16.55.1 or ERPNext 16.53.0 (source search for delegat/substitute/deputy/alternate approver; Workflow and Workflow Transition fields listed in row 22). HRMS (which has leave approvers) is not installed. Out of v1 per brief §3 → [later.md](later.md) | source search in the live backend container, 2026-11-29 | 2026-11-29 | answered |
| 17 | How a concurrent edit behaves (two sessions saving the same workflow). | **Same as row 3.** Two sessions saving the same Workflow or Budget: the second save with the `modified` it read gets 417 `TimestampMismatchError`; the same save without `modified` silently overwrites the first session's change. Two approvers on one PO: the second gets 417 `Not a valid Workflow Action` (apply_workflow reloads the PO) | `erp/stage1/probes/test_p17_concurrent_edit.py`, `evidence/P17.json` | 2026-11-29 | answered |
| 18 | Peak memory with ERPNext, one scratch site, Postgres and Keel running together. | **Partly: ~2.4 GiB idle, ~2.6 GiB peak of 12.89 GiB** for both benches (live + scratch with 2 sites) + pgvector 0.8.7 (empty) + a Keel **placeholder** that only sleeps, under the full probe suite (fresh clone + 38 tests). Largest: scratch MariaDB 711 MiB, scratch backend 621 MiB, live backend 526 MiB. 23 samples in 70 s (`docker stats` is slow), so short spikes may be missed. Keel's real memory is unknown until it exists | `erp/stage1/measure_peak_memory.py`, `evidence/P18.json` | 2026-11-29 | partial (Keel placeholder) |

Stage-1 "done when" also requires two results (brief §18 stage 1). Record them here:

| Item | Result | Evidence | Status |
|---|---|---|---|
| Hand-written scenarios pass on the hand-built Harrison site | | | open |
| The planted Slice 1 mismatch ($5,000 workflow vs $2,500 matrix) is observable | | | open |

## Additions approved after session 0
Approved 2026-11-24 (D-11). The reasons are in [architecture-review.md](architecture-review.md) under the A-ids given.

| # | Question | Answer | Evidence (script / scenario id) | Date | Status |
|---|---|---|---|---|---|
| 19 | Do the pinned frappe_docker / ERPNext v16 images run natively on arm64 (Apple M5)? If not, what does emulation cost in clone time and memory? (A-21, **answer first**) | **Yes, native.** Docker Hub publishes amd64 and arm64 for every v16 tag from v16.35.0 to v16.60.0. frappe_docker v4.2.0 `compose.yaml` hard-codes `platform: linux/amd64`, which would force emulation; `compose/keel-arm64.yaml` overrides it. Result: image `frappe/erpnext:v16.53.0` Architecture=arm64, `uname -m` in backend = `aarch64`. Emulation cost not measured (not needed) | Docker Hub tags API; `docker image inspect`; `compose/bench.sh live exec -T backend uname -m` | 2026-11-25 | answered |
| 20 | How is a live-site backup taken and copied out, with which access (container exec, bench CLI, API), and is there a narrow-credential ERPNext API path for it? (A-04, informs the D-06 helper) | **Only through the host.** `bench --site harrison.localhost backup` inside the live backend container (`docker exec`), and the file is copied out with `docker cp`. Both need the Docker socket, which is root over both benches. **No narrow-credential API path:** the only whitelisted backup methods are `schedule_files_backup` (files only, emails a link, needs email and the long worker) and `fetch_latest_backups` (lists existing backups). Both require **System Manager**. The live scheduler is off, so no scheduled backups exist either. Confirms D-06 (a fixed-command helper). The backup also writes `site_config_backup.json` with live DB credentials, which the clone script never copies | Frappe 16.55.1 source `desk/page/backups/backups.py:80`, `utils/backups.py:545`; `clone_live_to_scratch.sh` | 2026-11-29 | answered |
| 21 | What is the minimal role that can read Workflow, Budget, Role Permission, Server Script, Property Setter, Custom Field, Error Log and Version without System Manager, and can that role write through any whitelisted method? (A-10) | **Standard `Auditor` role + Custom DocPerm read rows, no System Manager.** Reads Workflow, Budget, Server Script, Property Setter, Custom Field, Error Log, Version, User and the managed doctypes. Role permissions per doctype: `frappe.desk.form.load.getdoctype` (the Custom DocPerm and DocType lists stay 403 even with a read row). Role holders: `frappe.client.get_list` on Has Role (parent User); the User record's roles table is permlevel 1 and comes back empty. **Writes:** 10 config and transaction write methods refused, but the role **can** add a comment, self-assign (ToDo), like a document and save its user settings. 14 methods tested; not every whitelisted method | `erp/stage1/probes/test_p21_read_only_role.py`, `evidence/P21.json` | 2026-11-29 | answered |
| 22 | §9 expected outcomes: how a below-threshold PO reaches "approved" under a workflow; whether zero or negative amounts are rejected on a PO; which setting governs duplicate supplier invoices. (A-12) | **Below threshold:** a lower-tier approver must press Approve (row 9); Workflow and Workflow Transition have no auto-transition field (`transition_tasks` run during a transition, they don't start one). **Amounts:** rate 0 is accepted and can be approved (total 0); a negative rate or qty is rejected (`Grand Total must be >= 0.0`); qty 0 is rejected (`InvalidQtyError`). **Duplicate supplier invoices:** Accounts Settings `check_supplier_invoice_uniqueness`, 0 on live, so the same bill number is accepted twice; with 1 the second is rejected | `erp/stage1/probes/test_p22_expected_outcomes.py`, `evidence/P22.json` | 2026-11-29 | answered |
| 23 | (Phase 2 step 2.4a) Can one Budget be checked against a cost centre and a fund together? | **No.** A Budget with `budget_against = Cost Center` and the Fund dimension field set is stored and submits, but ERPNext checks it as **two independent limits**: against the cost centre (spending with any fund counted: 1500 on Main with another fund → `BudgetError` "against Cost Center: Main - TOH") and against the fund (spending on any cost centre counted: 1500 on another cost centre with General Fund → `BudgetError` "against Fund General Fund"). Setting the fund on a cost-centre budget silently caps the whole fund at that amount. Keel refuses such budgets (approved 2026-12-06) | `erp/stage1/probes/test_p23_budget_cc_and_fund.py`, `evidence/P23.json` (fresh clone of live, scratch bench) | 2026-12-06 | answered |

## Native limitations found
- **Budget-blocked and awaiting-approval POs look identical in stored data** (both Pending, docstatus 0, no Error
  Log row). Affects row 14 and Investigate (brief §9): Keel needs its own record of the attempt or the HTTP error. Evidence P14.
- **A technical failure leaves no trace.** A transition condition that raises gives HTTP 500 to the caller, and the PO
  stays exactly like a never-submitted draft: no Version, no comment, no Error Log row. Brief §9 assumed an Error Log
  entry linked to the document. Evidence P14. [ADR 0006](adr/0006-keel-evidence-built-for-demo.md).

- **Workflow does not guard a plain submit.** Any user with Purchase Order submit permission can submit a Draft or Pending
  PO directly (`frappe.client.submit`, PUT `docstatus: 1`), and ERPNext sets the state to Approved. No approver, no amount
  tier, no self-approval check, no Workflow comment; only a Version row shows `docstatus 0 → 1` by that user. Budget Stop
  still applies. Brief §3 already says Keel "detects violations but cannot prevent them" here. Evidence P06.
- **Approved POs can be raised without re-approval.** Update Items (`update_child_qty_rate`) checks only the current
  state's `allow_edit` role, so Accounts Manager raised a head-approved 3000 PO to 9000. Evidence P06.
- **Bulk approval reports failure as success.** `bulk_workflow_approval` on a refused PO returns HTTP 200 with no message
  to the API caller, leaves the PO Pending and writes one Error Log row. Evidence P06.
- **A read-only role can still write collaboration records.** Auditor + read rows could add comments, ToDo
  assignments and likes on a PO (P21). Keel's claims must say "no configuration write path", not "no write path".
- **Zero-amount POs pass.** A rate-0 PO is accepted and approved (P22); only negative totals and qty 0 are rejected.
  Brief §9's "invalid amount → rejected" holds for negative amounts only.

Format: limitation · how it was observed (evidence id) · effect on the design · ADR if any.

## Custom Frappe functionality required
None recorded yet. Format: need · why native is insufficient (evidence id) · proposed component (for example
`keel_evidence`) · ADR.

## Gotchas (feed into the knowledge corpus, brief §10)
- **One Custom DocPerm row replaces all standard permissions of its doctype.** Frappe uses the custom rows instead of
  the standard DocPerm rows as soon as one exists (Frappe 16.55.1 `model/meta.py:637-650`, read 2026-12-07). A raw
  insert of one row removes every other role's access; the permission manager's `add` copies the standard rows first.
- **A fund on a cost-centre Budget is a second, separate limit.** It does not narrow the cost-centre budget to that fund;
  it adds a fund-wide limit of the same amount (P23, 2026-12-06).
- **Setup wizard, country Canada (ERPNext 16.53.0):** the chart-of-accounts list puts "Canada - Plan comptable pour les
  provinces francophones" (French account names) first, ahead of "Standard" and "Standard with Numbers", so it is easy to
  pick by default. Seen 2026-11-25: Company "Town of Harrison" was created with it (280 accounts, e.g. "Comptes
  fournisseurs - TOH"). Source: `erpnext/public/js/setup_wizard.js` `load_chart_of_accounts` → `get_charts_for_country(country, with_standard=True)`.
- **Compose relative paths** resolve against the first `-f` file's folder (`compose/frappe_docker/`), not the override's.
  A wrong bind-mount path makes Docker create an empty folder at that path silently. Seen 2026-11-25 (gateway.conf).
- **Budget monthly distribution rounding:** an amount distributed equally over 12 months gives `budget_distribution_total`
  2000.004 for 2000 (and 5000.004 for 5000), not the exact amount. Seen 2026-11-27 on BUDGET-00000001/3. Effect on
  Stop at the exact limit: unknown, to probe with S2.
- **Workflow save does not check reachability.** v16 saved and activated `PO order` with no transition out of Draft and
  no approval path below 5000 (config log rows 31–33). An audit has to check state reachability itself. Seen 2026-11-27.
- **Changing a field's type in the DocType form keeps its fieldname.** A Section Break changed to Data kept
  `section_break_ni9e`, so naming "By fieldname" `fund_name` silently fell back to random ids. Seen 2026-11-28 (config log row 35).
- **`frappe.db.rollback()` does not undo DocType creation.** Creating a DocType creates a table, and MariaDB commits DDL
  implicitly. A failed script on scratch left the new `Fund` DocType behind after rollback. Keel's config engine
  cannot treat a plan that creates doctypes as one transaction. Seen 2026-11-29.
- **`bench restore` needs an existing site** in v16, although its help mentions creating one. Create an empty
  frappe-only site first. The restored DB keeps live users' password hashes, so the clone script resets
  Administrator and deletes every other password and API secret (live Administrator password → 401 on the clone).
- **Budget "Stop" needs the matching applicable checkbox.** `action_if_annual_budget_exceeded_on_po = Stop` is ignored while
  `applicable_on_purchase_order = 0`. All four live Harrison budgets are like this (2026-11-29), so no PO is ever stopped.
- **Approver roles need document access too.** In v16, Accounts Manager has no Purchase Order access and Purchase Manager
  cannot read Item, so `apply_workflow` fails with PermissionError. Fixed by also giving Purchase User (config log row 42).
- **`allow_self_approval = 0` on the submit transition blocks the creator** from "Submit for Approval" too. Set it to 0
  only on Approve/Reject. Seen 2026-11-29 (P06).
- **Budget checkboxes are not editable after submit.** v16 has a "Revise Budget" button (`budget.revise_budget`): it
  cancels the budget and inserts a draft copy with `revision_of`, under a new number (not `-1`). Used for D-14.
- **A broken condition on one transition breaks the whole workflow.** A raising condition on Pending → Approve also
  made Draft → "Submit for Approval" fail with 500. Seen 2026-11-29 (P14).
- **Child-table PUT can report success without writing.** Re-sending a Workflow's states with the row ids of rows
  deleted earlier returned 200 but did not re-create them; sending the same rows without ids worked. Seen once on
  2026-11-29, cause not investigated. A config engine must read back after every write.
- **Cost Center rename leaves no Version row.** `update_cost_center` writes with `db.set_value` and renames with
  force; only an "Edit" comment records it, even with Track Changes on. Seen 2026-11-29 (P07, P11).
- **User roles are permlevel 1.** A role with User read sees an empty roles table; read role holders through Has Role
  with `parent = User` instead. Seen 2026-11-29 (P21).
- **Setup wizard is not saved until the last button.** Nothing is written (no Company, `setup_complete = 0`) until the
  final step is submitted. Seen 2026-11-25 in the frontend access log.
- **Currency values must be numbers over REST.** `Budget.validate_budget_amount` compares `budget_amount <= 0` without
  casting; a JSON string ("1501") raises TypeError → HTTP 500 (insert or update). Seen 2026-12-07 on the clone
  (`tests/integration/test_apply_scratch.py::test_revise_budget_on_a_clone`).
- **A Role cannot be deleted while a Custom DocPerm row names it** (HTTP 417 LinkExistsError), even with every flag
  0. Undo removes a permission row Keel added before deleting the role. Seen 2026-12-07 on scratch-test.
- **`permission_manager.update` ignores `if_owner`.** It finds the row by doctype, role and permlevel only
  (Frappe 16.55.1 `permissions.py:683`, source read, not probed); `remove` does match `if_owner`. Keel refuses a role
  with more than one row at a level (`keel_erpnext/writes.py`).
- **A custom DocType can be created over REST** (`POST /api/resource/DocType`, `custom = 1`) by Administrator on a
  site that is not in developer mode; the table exists at once. Seen 2026-12-07 on scratch-test
  (`test_doctype_create_applies_and_is_not_undone`).
