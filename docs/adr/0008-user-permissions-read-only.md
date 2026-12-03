# 0008: Keel reads and reports User Permission records, never writes them

- Status: accepted
- Date: 2026-12-02 (decision approved 2026-11-24 as D-05; ADR written before stage 2 as agreed)
- Approved by: Amrita (session 0 review, D-05)
- Brief rows affected: §6 managed scope ("User Permission restrictions by cost centre or department, where
  supported") is narrowed; consistent with #13 (Keel does not manage real people's accounts or role assignments)
- Source: [architecture-review.md A-03](../architecture-review.md); field check below

## Context
Brief §6 lists User Permission restrictions as a managed permission dimension. In Frappe a User Permission record
is keyed by a person. Checked 2026-12-02 in the Frappe 16.55.1 source on the scratch bench
(`frappe/core/doctype/user_permission/user_permission.json`): the fields are `user` (Link User, **required**),
`allow` (Link DocType, required), `for_value` (Dynamic Link, required), `is_default`, `apply_to_all_doctypes`,
`applicable_for`, `hide_descendants`. There is no role-level or group-level variant. If Keel wrote these records, it
would be managing individual people's access, which #13 rules out, and every staff change would show up as drift.

Case 001 makes this concrete. The procurement policy 5.2 says "Department Heads approve purchases for their own
department only". On live ERPNext that would normally be a User Permission per department head.

## Decision
Keel reads User Permission records and reports on them in audit and drift (who is restricted to what, and who is
not restricted where the policy implies they should be). It never creates, changes or deletes them. The managed
permission scope is doctype-level rights per managed role (Read, Create, Write, Submit, Cancel on the purchasing
doctypes), workflow transition permissions, and protected roles and escalation rules. A requirement that can only be
met with User Permissions, such as policy 5.2, is an **open question in the spec**, answered by a human. It is not
mapped to writes. The config engine's plan never contains a User Permission item, and the adapter's write path
refuses the doctype.

## Options considered
- **Read and report only (chosen).** Keeps Keel out of per-person access management (#13). The cost is that some
  policies, such as "own department only", are reported but not enforced by Keel.
- **Manage User Permissions from a people list in the spec.** Enforces more of the policy, but Keel would then own
  real people's access. Each hire, leave or transfer becomes a spec change, and drift becomes constant.
- **Drop the dimension entirely.** Simplest, but audit would miss a real control, so it was rejected.

## Consequences
- Security: Keel's write surface stays limited to roles and rules, not people.
- Maintenance: no people list in the spec.
- Limitation stated plainly: "Department Heads approve their own department only" is not enforced by Keel. Audit
  reports it.
- Tests (Phase 2): a negative test that the `keel_erpnext` write path refuses `User Permission`, and a plan-validation
  test that a spec cannot produce a User Permission plan item. Reporting tests arrive with stage-4 Audit.
