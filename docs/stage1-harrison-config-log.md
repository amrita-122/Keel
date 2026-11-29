# Harrison config log (task M2)

Every setting Amrita changes by hand on the live site `harrison.localhost` (ERPNext 16.53.0, Frappe 16.55.1).
Stage 2's config engine and the reverse mapping are built from this log, so record each change as it is made.
Never record passwords here.

Format: one row per change. "Screen" is the page or wizard step. "Doctype / field" is shown in the URL
(`/app/<doctype>/<name>`) or in the field's tooltip. Write "unknown" rather than guessing.

Rows 1–10 were read back from the site by Claude on 2026-11-25 (`frappe.get_all` / `get_single`, read-only) after the
third wizard run. Rows 11–25 were made by Amrita in the UI on 2026-11-27 and read back by Claude the same day
(`frappe.get_doc`, `Version`, read-only). ⚠ marks a setting that looks unintended and needs Amrita's decision. Two earlier runs were discarded by dropping the site: the first picked the French Canadian chart, the second
saved the company name in lowercase (see stage1-findings, Gotchas).

| # | Date | Screen | Doctype / record | Field | Value set | Notes |
|---|---|---|---|---|---|---|
| 1 | 2026-11-25 | Setup wizard | System Settings | language | en | |
| 2 | 2026-11-25 | Setup wizard | System Settings | country | Canada | Target market is Toronto (brief §1) |
| 3 | 2026-11-25 | Setup wizard | System Settings | time_zone | America/Toronto | |
| 4 | 2026-11-25 | Setup wizard | System Settings, Company | currency / default_currency | CAD | |
| 5 | 2026-11-25 | Setup wizard | User `clerk@harrison.example` | full_name | Town Clerk | Synthetic. The wizard gives it 44 roles (effectively an admin). Not a workflow test user |
| 6 | 2026-11-25 | Setup wizard | Company `Town of Harrison` | company_name, abbr | Town of Harrison, TOH | The abbreviation is a suffix on every account and cost-centre name |
| 7 | 2026-11-25 | Setup wizard | Company `Town of Harrison` | chart_of_accounts | Standard with Numbers | 100 accounts, e.g. `2110 - Creditors - TOH`. Not the French plan listed first |
| 8 | 2026-11-25 | Setup wizard | Fiscal Year `2026` | year_start_date, year_end_date | 2026-01-01, 2026-12-31 | Create FY 2027 before dates pass 2026-12-31 (task M2a) |
| 9 | 2026-11-25 | Setup wizard (automatic) | Cost Center | — | `Town of Harrison - TOH` (group) → `Main - TOH` | Created by the wizard, not chosen |
| 10 | 2026-11-25 | Setup wizard (automatic) | Company | default_payable_account, round_off_account | `2110 - Creditors - TOH`, `5212 - Round Off - TOH` | Created by the wizard. Also 5 warehouses |
| 11 | 2026-11-27 | Role Profile | Role Profile `Employee` | roles (Has Role) | Employee | |
| 12 | 2026-11-27 | User | User `amrita@harrison.example` | full_name, role_profiles | Amrita, [Employee] | ⚠ The user's own `roles` table is empty; only the profile is set. Unverified whether v16 applies profile roles at login |
| 13 | 2026-11-27 | Cost Center Tree | Cost Center `Sales - TOH` | cost_center_name, parent_cost_center, is_group | Sales, Town of Harrison - TOH, 0 | ⚠ Sales and Marketing match ERPNext's default Departments, not a town's |
| 14 | 2026-11-27 | Cost Center Tree | Cost Center `Accounting - TOH` | same | Accounting, Town of Harrison - TOH, 0 | |
| 15 | 2026-11-27 | Cost Center Tree | Cost Center `Marketing - TOH` | same | Marketing, Town of Harrison - TOH, 0 | ⚠ see row 13 |
| 16 | 2026-11-27 | Cost Center Tree | Cost Center `Human Resource - TOH` | same | Human Resource, Town of Harrison - TOH, 0 | |
| 17 | 2026-11-27 | Cost Center Tree | Cost Center `All departments - TOH` | same | All departments, Town of Harrison - TOH, **0 (leaf)** | ⚠ Named like a group, but it is a leaf, so nothing can sit under it |
| 18 | (unknown) | Cost Center Tree | Cost Center `Main - TOH` | is_group | 1 (the wizard created it as 0) | ⚠ No Version row, so when and how it changed is unknown. Company default cost_center still points to it, and a group cannot take postings |
| 19 | 2026-11-27 | Accounting Dimension | Accounting Dimension `Accounting Dimension Filter` | document_type, label, fieldname | Accounting Dimension Filter, Accounting Dimension Filter, accounting_dimension_filter | ⚠ **Not a Fund dimension.** It points at ERPNext's internal "Accounting Dimension Filter" doctype. A Fund dimension needs a doctype that holds fund names |
| 20 | 2026-11-27 | Budget | Budget `BUDGET-00000001` (submitted) | budget_against, cost_center, account, from/to_fiscal_year, budget_amount, distribution_frequency | Cost Center, Sales - TOH, 5111 - Cost of Goods Sold - TOH, 2026/2026, 2000, Monthly (equal) | Annual: **Stop** on MR, PO and actual. Monthly accumulated: Warn. `budget_distribution_total` = 2000.004 (rounding) |
| 21 | 2026-11-27 | Budget | Budget `BUDGET-00000002` (submitted) | same | Cost Center, Marketing - TOH, 5204 - Entertainment Expenses - TOH, 2026, 1500, Monthly | Same actions as row 20 |
| 22 | 2026-11-27 | Budget | Budget `BUDGET-00000003` (submitted) | same | Cost Center, Human Resource - TOH, 5201 - Administrative Expenses - TOH, 2026, 5000, Monthly | Same actions. Total 5000.004 |
| 23 | 2026-11-27 | Budget | Budget `BUDGET-00000004` (submitted) | same | Cost Center, Accounting - TOH, 5118 - Expenses Included In Valuation - TOH, 2026, 3600, Monthly | ⚠ 5118 is a stock-valuation system account, not a department expense account. Same actions |
| 24 | — | Workflow | — | — | none yet (superseded by row 31) | Workflow States Pending/Approved/Rejected and Actions Approve/Reject/Review exist, but they are ERPNext defaults, not created by Amrita |
| 25 | — | Role | — | — | no custom roles | All 48 roles are ERPNext standard |
| 26 | 2026-11-27 | Accounting Dimension | Accounting Dimension `Accounting Dimension Filter` | — | **deleted** | Fixes row 19 (Deleted Document log) |
| 27 | 2026-11-27 | Cost Center Tree | Cost Center `All departments - TOH` | — | **deleted** | Fixes row 17. `Main - TOH` is_group is back to 0 (fixes row 18; again no Version row) |
| 28 | 2026-11-27 | Budget | Budget `BUDGET-00000004` → cancelled; amended as `BUDGET-00000004-1` (submitted) | account | 5201 - Administrative Expenses - TOH (was 5118) | Fixes row 23. Same 3600 and actions. Cancel + amend keeps the old one at docstatus 2 |
| 29 | 2026-11-27 | DocType (new) | DocType `General Fund` (custom=1) | module, autoname, fields | Portal, none (hash names), no data fields | ⚠ 0 records. With no name field or naming rule, fund records get random ids, so "General Fund" or "Water Fund" can't be record names. The doctype is named after one fund, not the list of funds |
| 30 | 2026-11-27 | Accounting Dimension | Accounting Dimension `General Fund` | document_type, fieldname | General Fund, general_fund | Adds a `general_fund` Custom Field to PO, Sales Order, Payment Request and many other doctypes. ⚠ Mandatory-on-GL not set (row 5 of findings) |
| 31 | 2026-11-27 | Workflow | Workflow `PO order` | document_type, is_active, workflow_state_field | Purchase Order, 1, workflow_state | |
| 32 | 2026-11-27 | Workflow | `PO order` → states | state / doc_status / allow_edit | Draft 0 Accounts Manager; Pending 0 Accounts Manager; Approved 1 Accounts Manager; Rejected **2** Accounts Manager | Workflow State `Draft` was created new. send_email=1 on all (no email account, so nothing is sent) |
| 33 | 2026-11-27 | Workflow | `PO order` → transitions (superseded by row 40) | state → action → next_state, allowed, condition | Pending → Approve → Approved, Accounts Manager, `doc.grand_total >= 5000` | ⚠ Only transition. See the problems listed for Amrita on 2026-11-27 |
| 34 | 2026-11-28 | Accounting Dimension, DocType | `General Fund` (both) | — | **deleted** by Amrita | Deleted Document log 00:00 and 00:03 |
| 35 | 2026-11-28 | DocType (new) | DocType `Fund` (custom, module Accounts) | field `section_break_ni9e` labelled "Fund Name" (Data, reqd, unique); autoname `fund_name` | — | By Amrita. The field kept the internal name from when it was a Section Break, and autoname pointed at a field that did not exist, so the record got id `k4gm12s8q7`. Repaired in row 38 |
| 36 | 2026-11-28 | Accounting Dimension | Accounting Dimension `Fund` | document_type, fieldname | Fund, fund | By Amrita. Adds Link field `fund` (options Fund) to Purchase Order and other doctypes |
| 37 | 2026-11-28 | Fund | Fund `k4gm12s8q7` | section_break_ni9e | General Fund | By Amrita. Replaced in row 38 |

Rows 38–41 were made **by Claude at Amrita's request on 2026-11-29** ("please do it yourself"), with
`erp/stage1/config/m2_finish.py` run via `bench execute` on the live site. It was first tested on scratch against a copy of
the same state, and a second run changed nothing. Read back independently afterwards. Values chosen by Claude were kept
minimal: standard ERPNext roles, Amrita's fund name, and the brief's planted $5,000. The README must not describe these
rows as hand-built.

| # | Date | Screen | Doctype / record | Field | Value set | Notes |
|---|---|---|---|---|---|---|
| 38 | 2026-11-29 | (script) | DocType `Fund`; Fund records | fields, autoname, naming_rule, title_field | added `fund_name` (Data, reqd, unique, in list); removed `section_break_ni9e`; `field:fund_name`, By fieldname, fund_name | `k4gm12s8q7` deleted and re-created as Fund `General Fund` (nothing linked to it: 0 PO, MR, JE, GL entries) |
| 39 | 2026-11-29 | (script) | User `requester@harrison.example`, `dept.head@harrison.example`, `finance@harrison.example` | first/last name, roles | Harrison Requester → Purchase User; Department Head → Purchase Manager; Finance Manager → Accounts Manager | No passwords set, so they cannot log in on live. send_welcome_email 0. Scenario runs set passwords on scratch clones only |
| 40 | 2026-11-29 | (script) | Workflow `PO order` → states | state / doc_status / allow_edit | Draft 0 Purchase User; Pending 0 Purchase Manager; Approved 1 Accounts Manager; Rejected **0** Purchase Manager | send_email kept as Amrita set it (1) |
| 41 | 2026-11-29 | (script) | Workflow `PO order` → transitions; Workflow Action Master `Submit for Approval` (new) | state → action → next_state, allowed, condition | Draft → Submit for Approval → Pending, Purchase User · Pending → Approve → Approved, Purchase Manager, `doc.grand_total < 5000` · Pending → Approve → Approved, Accounts Manager, `doc.grand_total >= 5000` · Pending → Reject → Rejected, Purchase Manager · same for Accounts Manager | $5,000 is the planted Slice 1 mismatch (the matrix will say $2,500). `allow_self_approval` = 1 on every transition (default, not changed; checklist row 6). Two tiers only, so a third tier comes from Amrita's matrix (M3) |
| 42 | 2026-11-29 | (script, Claude) | User `dept.head@…`, `finance@…` | roles | + Purchase User | Fixes Claude's own row 39: approvers could not open POs or Items (clone probe). Tested on a clone first |

Row 43 was made **by Claude on 2026-11-29 after Amrita approved D-14** ("fix it on live"), with
`erp/stage1/config/d14_budget_checks.py` run by `erp/stage1/config/run_in_site.sh live harrison.localhost … --live-write`.
Tested first on clone `harrison-d14.localhost`; a second run on live changed nothing. Read back afterwards.

| # | Date | Screen | Doctype / record | Field | Value set | Notes |
|---|---|---|---|---|---|---|
| 43 | 2026-11-29 | (script, Claude; same as the "Revise Budget" button) | Budget `BUDGET-00000001`, `-02`, `-03`, `-04-1` → cancelled; revised as `BUDGET-00000005` (Sales), `-06` (Marketing), `-07` (Human Resource), `-08` (Accounting), submitted, `revision_of` set | applicable_on_material_request, applicable_on_purchase_order | 1, 1 (were 0, 0) | D-14. Amounts, accounts, monthly distribution (incl. the 2000.004 / 5000.004 rounding) and Amrita's actions (annual Stop, monthly Warn on MR, PO and actual) unchanged |
