# Harrison config log (task M2)

Every setting Amrita changes by hand on the live site `harrison.localhost` (ERPNext 16.53.0, Frappe 16.55.1).
Stage 2's config engine and the reverse mapping are built from this log, so record each change as it is made.
Never record passwords here.

Format: one row per change. "Screen" is the page or wizard step. "Doctype / field" is shown in the URL
(`/app/<doctype>/<name>`) or in the field's tooltip. Write "unknown" rather than guessing.

Rows 1–10 were read back from the site by Claude on 2026-11-25 (`frappe.get_all` / `get_single`, read-only) after the
third wizard run. Two earlier runs were discarded by dropping the site: the first picked the French Canadian chart, the second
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
| 11 | | | | | | Amrita: next rows from here (M2) |
