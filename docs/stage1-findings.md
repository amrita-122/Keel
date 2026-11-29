# Stage-1 findings

The output of stage 1 (brief §20). Each answer either confirms the design or becomes a decision in brief §19 via an ADR.
Every answer must cite its evidence: a probe script or scenario id, plus the ERPNext and Frappe versions it ran on.
Unverified answers stay **open**.

Environment the answers apply to (fill in during Phase 1): ERPNext `16.53.0` · Frappe `16.55.1` · frappe_docker tag `v4.2.0` ·
host `Apple M5, 24 GB, macOS 27.0` · image architecture `arm64, runs natively (no emulation)` · Docker memory limit `12.89 GiB reported by Docker (Amrita set 8 GB; not applied?)`.

## Checklist (brief §20, verbatim)

| # | Question | Answer | Evidence (script / scenario id) | Date | Status |
|---|---|---|---|---|---|
| 1 | How long a backup-restore clone takes, for an empty site and one with a few thousand transactions. | **Partly.** Config-only Harrison (1.08 MB gzipped SQL): **14.1 s** end to end on the scratch bench: live `bench backup` 1.1 s, copy 0.1 s, empty site 6.4 s, restore 3.5 s, hygiene 2.7 s. Not yet measured: a site with a few thousand transactions (needs a seed on a scratch clone, never on live) | `erp/stage1/clone_live_to_scratch.sh`, `evidence/clone-harrison-clone.json` | 2026-11-29 | partial |
| 2 | What v16 records when a submission is blocked by a budget Stop or a validation error (Error Log, draft, nothing). | **Nothing is stored.** Approving a PO over a Stop budget returns HTTP 417 `BudgetError` to the caller only. The PO stays in its previous workflow state (Pending, docstatus 0), and 0 Error Log rows are added. Validation-error case not separately tested | `erp/stage1/explore/*.py`, `evidence/workflow-budget-20261129.json` | 2026-11-29 | answered (budget case) |
| 3 | Whether a save is rejected when the document's modified is stale. | **Yes, if the client sends `modified`.** PUT `/api/resource/<doctype>/<name>` with a stale `modified` → HTTP 417 `TimestampMismatchError`, nothing changed. A PUT **without** `modified` is accepted (last write wins). So Keel's compare-and-set must always send `modified`. Shown on ToDo (generic Document.save). Budget (submittable) and Workflow still to re-check once Harrison config is on scratch | `erp/stage1/probes/test_p03_stale_modified.py`, `evidence/P03.json` | 2026-11-26 | partial |
| 4 | Whether a Budget can be set against an accounting dimension (fund), or only cost centre and project. | **Partly.** A Budget with `budget_against = "Fund"` (an accounting dimension) can be created (draft), although DocField options list only Cost Center and Project. Submit and enforcement not yet tested | `erp/stage1/explore/*.py`, `evidence/workflow-budget-20261129.json` | 2026-11-29 | partial |
| 5 | Whether the fund dimension can be mandatory on every GL entry. | | | | open |
| 6 | Whether a workflow transition can forbid self-approval. | **Partly.** A user without the transition's role is refused (417 `Not a valid Workflow Action`). Every transition has `allow_self_approval` (default 1). Whether setting it to 0 stops an owner who holds the approver role is not yet tested | `erp/stage1/explore/*.py`, `evidence/workflow-budget-20261129.json` | 2026-11-29 | partial |
| 7 | Whether Track Changes can be switched on for Budget and Workflow so version history exists. | | | | open |
| 8 | Whether company setup for a new client site can be automated over the API. | | | | open |
| 9 | Which approval shapes Workflow supports natively (amount conditions, parallel approvers). | **Amount conditions: yes.** Transition `condition` (Python expression on `doc`) routes correctly: 3000 → Purchase Manager only, 5000 and 6000 → Accounts Manager only (`>= 5000` is inclusive). Parallel or multi-approver: no native support seen in Workflow (one transition = one actor). Not probed further | `erp/stage1/explore/*.py`, `evidence/workflow-budget-20261129.json` | 2026-11-29 | answered |
| 10 | At which stages a budget Stop applies (Material Request, Purchase Order, actual expense). | **MR and PO: yes; actual expense: not yet tested.** Each stage needs its own `applicable_on_*` checkbox. `action_if_annual_budget_exceeded_on_po = Stop` alone does nothing while `applicable_on_purchase_order = 0` (all four live budgets). With it on: PO approval blocked; MR blocked and the check counts committed POs ("collectively") | `erp/stage1/explore/*.py`, `evidence/workflow-budget-20261129.json` | 2026-11-29 | partial |
| 11 | Whether the Frappe rename API works for Cost Center and other managed doctypes, and what it updates. | | | | open |
| 12 | How to disable outgoing email and pause the scheduler on one site after a restore. | **Yes, per site.** Email: site config `mute_emails=1` (`frappe.are_emails_muted()`) plus DB default `suspend_email_queue=1` (checked in `email/queue.py` and `EmailQueue.can_send_now`). Scheduler: `bench --site X scheduler disable` (System Settings `enable_scheduler`, stored **in the DB**, so restore overwrites it and it must be set after) plus `scheduler pause` (site config `pause_scheduler`, survives a restore). On the clone, a `frappe.sendmail(now=True)` stayed `Not Sent` after `flush()`. Caveat: the clone also has no Email Account and no egress, so this run does not isolate the effect of the mute flag alone | `clone_live_to_scratch.sh` (hygiene step), `evidence/clone-harrison-clone.json`, mail probe 2026-11-29 | 2026-11-29 | answered |
| 13 | How workflow transitions are triggered over the API, and what happens to documents sitting in a state that is removed. | | | | open |
| 14 | For each of the five evidence states (never submitted, awaiting approval, rejected by an approver, blocked by budget, technical failure), where ERPNext records it, and whether the states can be told apart. | | | | open |
| 15 | Whether budget checks can apply at Material Request and Purchase Order stage, and whether budgets can be set per fund. | **Yes at MR and PO, when the `applicable_on_material_request` / `applicable_on_purchase_order` checkboxes are on.** Source rule (`budget.py:175`): MR requires PO and actual also on, and PO requires actual. Per fund: see row 4 | `erp/stage1/explore/*.py`, `evidence/workflow-budget-20261129.json` | 2026-11-29 | answered (stage) / partial (fund) |
| 16 | Whether temporary delegation of approval authority exists natively. | | | | open |
| 17 | How a concurrent edit behaves (two sessions saving the same workflow). | | | | open |
| 18 | Peak memory with ERPNext, one scratch site, Postgres and Keel running together. | | | | open |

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
| 21 | What is the minimal role that can read Workflow, Budget, Role Permission, Server Script, Property Setter, Custom Field, Error Log and Version without System Manager, and can that role write through any whitelisted method? (A-10) | | | | open |
| 22 | §9 expected outcomes: how a below-threshold PO reaches "approved" under a workflow; whether zero or negative amounts are rejected on a PO; which setting governs duplicate supplier invoices. (A-12) | | | | open |

## Native limitations found
- **Budget-blocked and awaiting-approval POs look identical in stored data** (both Pending, docstatus 0, no Error
  Log row). Affects row 14 and Investigate (brief §9): Keel needs its own record of the attempt or the HTTP error. evidence/workflow-budget-20261129.json.

Format: limitation · how it was observed (evidence id) · effect on the design · ADR if any.

## Custom Frappe functionality required
None recorded yet. Format: need · why native is insufficient (evidence id) · proposed component (for example
`keel_evidence`) · ADR.

## Gotchas (feed into the knowledge corpus, brief §10)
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
- **Setup wizard is not saved until the last button.** Nothing is written (no Company, `setup_complete = 0`) until the
  final step is submitted. Seen 2026-11-25 in the frontend access log.
