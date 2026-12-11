# Spec format (schema_version 1)

The models are in `packages/keel_spec/src/keel_spec/models.py`. The full worked example is a made-up village,
written by Claude to show the format: `packages/keel_spec/examples/example-village.yaml`. This page says what each
part means and which rules the loader enforces. It says nothing about any benchmark case.

Check a file: `uv run python -m keel_spec check <file>`. It prints `OK` and the requirements hash, or `INVALID`
with every validation error and where it is.

## Top level
| Key | Meaning |
|---|---|
| `schema_version` | Always `1` for now |
| `spec_version` | Integer ≥ 1. Goes up with every approved change |
| `client` | Keel id of the client |
| `requirements` | What the client asked for (below). **Only this block is in the requirements hash** |
| `provenance` | One entry per requirement id: where it came from |
| `open_questions` | Contradictions, gaps and things Keel cannot do. Never guessed |
| `implementation` | The ERPNext objects that realise the requirements. Keel fills this in (Phase 2 step 2.4); leave it out |

## Rules for every file
- **Ids** are lower case: letters, digits and `-`, starting with a letter, up to 64 characters, e.g. `dept-roads`.
  Ids are unique across all requirement kinds, and references must point to an id of the right kind.
- **Unknown keys are errors**, so a typo like `ammount` is caught.
- **Duplicate keys are errors.** Plain YAML would silently keep the last one.
- **Quote codes and account numbers** (`number: "5310"`). An unquoted number is rejected, so leading zeros are never lost.
- **Money** has at most 2 decimals and is stored with exactly 2, so `18000` and `18000.00` are the same.
- **Dates** are `YYYY-MM-DD`.
- Python object tags (`!!python/...`) are rejected (ADR 0009).
- The order of list items does not matter, except for approval `tiers`.

## requirements
| Block | Fields | Rules |
|---|---|---|
| `organization` | `name`, `abbreviation` (A–Z, 0–9, up to 10), `country`, `currency` (ISO code, e.g. `CAD`), `timezone` (IANA name such as `America/Toronto`, optional) | `timezone` is needed only to build an empty site |
| `fiscal_years` | `id`, `start`, `end` | `end` after `start`; at least one |
| `accounts` | `id`, `number`, `name`, `root_type` (`asset` / `liability` / `equity` / `income` / `expense`), `is_group` (default false), `parent` (id of a group account, optional) | Numbers unique. A parent must be a group with the same root type |
| `departments` | `id`, `code`, `name` | Codes unique |
| `funds` | `id`, `code`, `name` | Codes unique |
| `budgets` | `id`, `fiscal_year`, `department`, `account`, `fund` (optional), `amount`, `annual_overrun` and `monthly_overrun` (`stop` / `warn` / `ignore`; monthly defaults to `ignore`), `checked_at` (one or more of `material_request`, `purchase_order`, `actual_expense`) | Account must be a non-group `expense` account. At most one budget per fiscal year + department + account + fund |
| `roles` | `id`, `name`, `description`, `may` (map from document to actions), `protected` (default false) | Documents: `material_request`, `purchase_order`, `purchase_receipt`, `purchase_invoice`, `budget`. Actions: `read`, `create`, `write`, `submit`, `cancel`. A protected role is never granted or widened by Keel |
| `approval_rules` | `id`, `document`, `amount_includes_tax`, `self_approval_allowed`, `higher_tier_may_approve`, `tiers` | One rule per document |
| `tiers` (in a rule) | `up_to` (inclusive upper limit; `null` = no limit), `approver_roles` (role ids), `approver_scope` (`any` or `own_department`) | Listed from lowest to highest. Limits strictly increase. Only the last tier has `up_to: null`, and it must. `own_department` needs per-person User Permissions, which Keel never writes (ADR 0008), so it is reported but not enforced |

## What ERPNext can realise (checked by `python -m keel_config diff`)
Some valid specs cannot be built in ERPNext 16.53.0. The diff lists them under **BLOCKED** with the evidence, and
they need an answer (usually a spec change) before any apply:
- **A budget with both `department` and `fund`.** ERPNext checks a fund on a cost-centre budget as a separate,
  fund-wide limit (probe P23). Give each budget a department only.
- **`checked_at` combinations.** `material_request` needs `purchase_order` and `actual_expense`; `purchase_order`
  needs `actual_expense` (stage-1 row 15).
- **Account numbers 1000, 2000, 3000, 4000, 5000** are the root accounts of the "Standard with Numbers" chart.
  An account without `parent` is placed under the root of its `root_type`. Accounts (and budgets) under a refused
  account are refused too.
- Department `code` and fund `code` are kept in the spec only; they are not written to ERPNext (a cost-centre number
  would change the record's name).
- `organization` is a reserved requirement id. A provenance entry for it is optional.
- **A role's `may` is complete.** For each of the five purchasing documents, a role gets exactly the listed actions;
  a document that is not listed means no access, and the diff plans to remove existing access (standard ERPNext
  roles included). List every purchasing document each role needs.
- **Approval rules: purchase orders only** in Phase 2; rules for other documents are blocked as `not_mapped_yet`.
  Requesters are the roles that may `create` purchase orders. A tier approves amounts up to and including `up_to`;
  `amount_includes_tax: true` compares `grand_total` (P09), `false` compares `net_total` (proven on a new site,
  `tests/integration/test_empty_site_build.py`).
  Reject has the same amount limits as Approve. Self-approval is always allowed on "Submit for Approval".
- **Reported, not blocking:** `approver_scope: own_department` (needs User Permissions, ADR 0008), an approver
  role without read, write and submit on Purchase Order, and that users also need a role for supporting records
  (Item, Supplier...).
- **Protected roles** are never given a permission they do not already have; a plan that would is blocked.
- **Empty sites** ([ADR 0012](adr/0012-empty-site-setup-plan.md)). On a site where ERPNext's setup has not run, the
  first plan only runs the setup wizard: company, the "Standard with Numbers" chart, and the earliest fiscal year.
  After applying it, plan again for the rest. Without `organization.timezone` that first plan is blocked. Account
  numbers that already exist in the chart are matched by number, not created: the plan updates their name and parent
  (follows from the natural key; not yet exercised on a site).

## provenance
Every requirement id needs an entry, and every entry needs a requirement id:
```yaml
budget-x:
  status: confirmed            # or assumed
  sources:                     # one or more
    - kind: workbook_cell      # workbook_cell / document_text / ticket / human_answer
      document: some-file.xlsx # file name, ticket id, or the open-question id for a human answer
      location: "Sheet!D6"     # cell, section number, ...
      quote: ""                # optional exact text
```

## open_questions
`id`, `question`, `about` (requirement ids, optional), `status` (`open` or `answered`), `answer`. An answer is
required exactly when the status is `answered`.

## What changes which hash
- Requirements hash: any value inside `requirements` changes it. `spec_version`, provenance, open questions, the
  implementation layer, list order and money spelling do not.
- Plan hash: computed by the config engine over the desired changes (step 2.4 onwards).
