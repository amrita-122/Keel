"""ERPNext write procedures that are more than one REST call (Phase 2 step 2.5b). Each one reads where an earlier,
interrupted attempt got to before writing, so calling it again after a crash finishes the job instead of repeating it.

Permissions (Frappe 16.55.1 source, read 2026-12-07):
- `permission_manager.add(parent, role, permlevel)` copies the doctype's standard rows into Custom DocPerm first
  (`setup_custom_perms`), then creates the role's row with `read = 1` (`permissions.py:702-737`). If an `if_owner = 0`
  row exists it only shows a message.
- `permission_manager.update(doctype, role, permlevel, ptype, value, if_owner)` also copies first, then sets one flag
  on the row found by doctype, role and permlevel **only**: `if_owner` is not part of the lookup
  (`permissions.py:683`). So Keel refuses (needs a human) when a role has more than one row at that level.
- `permission_manager.remove(doctype, role, permlevel, if_owner)` deletes the rows matching all four
  (`permission_manager.py:161-177`). Keel uses it only to undo a row it added.
- None of them takes `modified`, so Keel compares first: a race window of one round trip, as for deletes.
- A raw insert of one Custom DocPerm would remove every other role's access (`model/meta.py:637-650`); ErpClient
  refuses every raw Custom DocPerm write (NEVER_WRITTEN).

Empty sites: `setup_site` runs the setup wizard once and reads back what it made (plan rule R5, stage-1 row 8).

Budgets: `revise_budget(budget_name)` cancels a submitted Budget and inserts a draft copy with `revision_of` in one
request (`budget.py:879-890`), so Frappe commits both or neither. Keel then sets the changed fields on the draft and
submits it, each with compare-and-set.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, cast

from pydantic import JsonValue

from keel_erpnext.client import ErpClient, Precondition, mismatched_fields
from keel_erpnext.errors import Conflict, ReadBackMismatch
from keel_erpnext.mapping import PERM_FLAGS
from keel_erpnext.reader import CUSTOM_DOCPERM, STANDARD_PREFIX, ErpReader
from keel_erpnext.rules import REVISE_BUDGET, SETUP_WIZARD, SYSTEM_SETTINGS, setup_complete

PERMISSION_ADD = "frappe.core.page.permission_manager.permission_manager.add"
PERMISSION_UPDATE = "frappe.core.page.permission_manager.permission_manager.update"
PERMISSION_REMOVE = "frappe.core.page.permission_manager.permission_manager.remove"


class NeedsHuman(Exception):
    """The site is in a state these procedures will not guess about."""


# ---------------------------------------------------------------- permissions


def effective_permission(reader: ErpReader, key: Mapping[str, JsonValue]) -> tuple[str, Mapping[str, Any]] | None:
    """The row in effect for `key`: a custom row if the doctype is customised, else a `standard:` row."""
    names = reader.find(CUSTOM_DOCPERM, key)
    if not names:
        return None
    if len(names) > 1:
        raise NeedsHuman(f"{len(names)} permission rows match {dict(key)}")
    return names[0], reader.get(CUSTOM_DOCPERM, names[0])


def write_permission(
    client: ErpClient,
    reader: ErpReader,
    key: Mapping[str, JsonValue],
    flags: Mapping[str, JsonValue],
    *,
    expected: tuple[str | None, str | None] | None,
    expected_flags: Mapping[str, JsonValue] | None = None,
) -> dict[str, Any]:
    """Make the row in effect for `key` (permlevel, if_owner 0) hold `flags`, through the permission manager.

    `expected` is (row name, modified) as planned and is checked before any write: (None, None) means "no row"; a
    `standard:` name means "the doctype is not customised"; if an earlier write in the same run has since copied the
    standard rows, the copy is accepted when it still holds `expected_flags` (the planned values of the flags Keel is
    changing; the plan records no others, so a change to another flag of that copy is caught only by the next plan).
    Pass None when
    resuming an interrupted write: the current state then decides what is left to do."""
    if key.get("if_owner") not in (0, False):
        raise NeedsHuman("Keel manages only if_owner = 0 permission rows")
    parent, role, permlevel = str(key["parent"]), str(key["role"]), int(str(key["permlevel"]))
    current = effective_permission(reader, key)
    same_level = reader.find(CUSTOM_DOCPERM, {"parent": parent, "role": role, "permlevel": permlevel})
    if len(same_level) > (0 if current is None else 1):
        raise NeedsHuman(
            f"{role!r} has an owner-only permission row on {parent!r}; Frappe's update cannot tell the rows apart"
        )
    if expected is not None:
        _check_permission_precondition(key, current, expected, expected_flags or {})
    if current is None:
        client.call_write(PERMISSION_ADD, {"parent": parent, "role": role, "permlevel": permlevel}, precondition=None)
        current = effective_permission(reader, key)
        if current is None:
            raise ReadBackMismatch(f"permission {parent}/{role}: add returned success but no row exists", fields=[])
    for flag in PERM_FLAGS:
        if flag in flags and not _same_flag(current[1].get(flag), flags[flag]):
            args = {"doctype": parent, "role": role, "permlevel": permlevel, "ptype": flag,
                    "value": int(bool(flags[flag])), "if_owner": 0}  # fmt: skip
            client.call_write(PERMISSION_UPDATE, args, precondition=None)
    final = effective_permission(reader, key)
    bad = sorted(flags) if final is None else [f for f in flags if not _same_flag(final[1].get(f), flags[f])]
    if final is None or bad:
        raise ReadBackMismatch(f"permission {parent}/{role}: flags not as requested after writing", fields=bad)
    return {**final[1], "name": final[0]}


def remove_permission(
    client: ErpClient, reader: ErpReader, key: Mapping[str, JsonValue], *, expected: tuple[str, str | None] | None
) -> None:
    """Remove the custom row for `key` (undo of a row Keel added). `expected` = (row name, modified) as Keel recorded
    after adding it, checked first; None when resuming, where an already removed row means done."""
    current = effective_permission(reader, key)
    if current is None:
        if expected is None:
            return
        raise Conflict(f"the permission row for {dict(key)} no longer exists")
    if expected is not None and (current[0] != expected[0] or str(current[1].get("modified")) != str(expected[1])):
        raise Conflict(f"the permission row for {dict(key)} changed since Keel added it")
    if expected is None and current[0].startswith(STANDARD_PREFIX):
        raise NeedsHuman(f"the doctype's custom permissions were reset; nothing of Keel's to remove for {dict(key)}")
    args = {"doctype": key["parent"], "role": key["role"], "permlevel": key["permlevel"], "if_owner": 0}
    client.call_write(PERMISSION_REMOVE, args, precondition=None)
    if effective_permission(reader, key) is not None:
        raise ReadBackMismatch(
            f"permission {key['parent']}/{key['role']}: remove returned success, row remains", fields=[]
        )


def _check_permission_precondition(
    key: Mapping[str, JsonValue],
    current: tuple[str, Mapping[str, Any]] | None,
    expected: tuple[str | None, str | None],
    expected_flags: Mapping[str, JsonValue],
) -> None:
    name, modified = expected
    found = None if current is None else current[0]
    copied = (
        name is not None
        and name.startswith(STANDARD_PREFIX)
        and current is not None
        and not current[0].startswith(STANDARD_PREFIX)
    )
    if copied and current is not None:
        if any(not _same_flag(current[1].get(f), v) for f, v in expected_flags.items()):
            raise Conflict(f"the permission row for {dict(key)} changed since the plan (flags differ)")
        return
    if found != name:
        raise Conflict(f"the permission row for {dict(key)} changed since the plan ({name} → {found})")
    customised = current is not None and not current[0].startswith(STANDARD_PREFIX)
    if customised and current is not None and str(current[1].get("modified")) != str(modified):
        raise Conflict(f"permission row {current[0]} changed since the plan (modified differs)")


def _same_flag(stored: Any, wanted: JsonValue) -> bool:
    return int(bool(stored)) == int(bool(wanted))


# ---------------------------------------------------------------- budgets


def revise_budget(
    client: ErpClient,
    old_name: str,
    desired: Mapping[str, JsonValue],
    *,
    expected_modified: str,
    resuming: bool,
) -> dict[str, Any]:
    """Change a submitted Budget's fields that are not allow-on-submit: revise, update the draft, submit it.

    First attempt: the old budget must still be submitted with `expected_modified`. Resuming: a cancelled old budget
    with exactly one open revision is continued from where it stopped."""
    old = client.get_doc("Budget", old_name)
    status = old.get("docstatus")
    if status == 1:
        pre = Precondition("Budget", old_name, expected_modified)  # compare-and-set checked by call_write
        new_name = str(client.call_write(REVISE_BUDGET, {"budget_name": old_name}, precondition=pre))
    elif status == 2 and resuming:
        revisions = client.get_list(
            "Budget", fields=("name",), filters=[["revision_of", "=", old_name], ["docstatus", "!=", 2]]
        )
        if len(revisions) != 1:
            raise NeedsHuman(f"Budget {old_name!r} is cancelled and has {len(revisions)} open revisions")
        new_name = str(revisions[0]["name"])
    elif status == 2:
        raise Conflict(f"Budget {old_name!r} was cancelled since the plan")
    else:
        raise NeedsHuman(f"Budget {old_name!r} is a draft; expected a submitted budget")
    new = client.get_doc("Budget", new_name)
    if new.get("docstatus") == 0:
        if list(mismatched_fields(desired, new)):
            new = client.update("Budget", new_name, dict(desired), expected_modified=str(new["modified"]))
        new = client.submit("Budget", new_name, expected_modified=str(new["modified"]))
    if bad := sorted(mismatched_fields(desired, new)):
        raise ReadBackMismatch(f"Budget {new_name!r} does not hold the requested values after revise", fields=bad)
    return new


# ---------------------------------------------------------------- empty-site setup

_SETUP_READ_BACK: dict[str, tuple[str, str]] = {
    "company_name": ("Company", "company_name"),
    "company_abbr": ("Company", "abbr"),
    "currency": ("Company", "default_currency"),
    "country": ("Company", "country"),
    "chart_of_accounts": ("Company", "chart_of_accounts"),
    "timezone": (SYSTEM_SETTINGS, "time_zone"),
    "fy_start_date": ("Fiscal Year", "year_start_date"),
    "fy_end_date": ("Fiscal Year", "year_end_date"),
}
"""Wizard answer → where it is stored. `language`, `enable_telemetry` and `setup_demo` are not read back."""


def setup_site(
    client: ErpClient, reader: ErpReader, args: Mapping[str, JsonValue], *, resuming: bool
) -> dict[str, Any]:
    """Run ERPNext's setup wizard on an empty site (plan rule R5), then read back what it made.

    The wizard takes no `modified`; its precondition is `setup_complete = 0`, read just before the call (a race window
    of one round trip, as for deletes). Frappe itself returns "ok" without doing anything when setup is already
    complete or another wizard call holds its lock (`setup_wizard.py:59-74`), so "ok" is never taken as proof: the
    Company, its fiscal year and System Settings are read back. Resuming after an unknown outcome, a completed setup
    whose Company holds the requested values counts as done. Returns the Company with the read-back answers."""
    if setup_complete(reader):
        if not resuming:
            raise Conflict("the site was set up since the plan (System Settings setup_complete is 1)")
        return _read_back_setup(client, reader, args)
    reply = client.call_write(SETUP_WIZARD, {"args": json.dumps(dict(args))}, precondition=None)
    if reply != {"status": "ok"}:
        raise ReadBackMismatch(f"the setup wizard replied {reply!r}, not ok", fields=[])
    if not setup_complete(reader):
        raise ReadBackMismatch("the setup wizard replied ok but setup_complete is still 0", fields=["setup_complete"])
    return _read_back_setup(client, reader, args)


def _read_back_setup(client: ErpClient, reader: ErpReader, args: Mapping[str, JsonValue]) -> dict[str, Any]:
    names = reader.find("Company", {"company_name": args["company_name"]})
    if len(names) != 1:
        raise NeedsHuman(f"setup is complete but {len(names)} companies are named {args['company_name']!r}")
    company = client.get_doc("Company", names[0])
    fy_key: dict[str, JsonValue] = {"year_start_date": args["fy_start_date"], "year_end_date": args["fy_end_date"]}
    fys = reader.find("Fiscal Year", fy_key)
    sources: dict[str, Mapping[str, Any]] = {
        "Company": company,
        SYSTEM_SETTINGS: reader.get(SYSTEM_SETTINGS, SYSTEM_SETTINGS),
        "Fiscal Year": client.get_doc("Fiscal Year", fys[0]) if len(fys) == 1 else {},
    }
    stored = {key: sources[doctype].get(field) for key, (doctype, field) in _SETUP_READ_BACK.items()}
    if bad := sorted(k for k in _SETUP_READ_BACK if str(stored[k]) != str(args.get(k))):
        raise NeedsHuman(f"after setup the site does not hold the requested values: {', '.join(bad)}")
    return {**stored, "name": company["name"], "modified": company.get("modified")}


# ---------------------------------------------------------------- child tables

CHILD_IDENTITY: dict[tuple[str, str], tuple[str, ...]] = {
    ("Workflow", "states"): ("state",),
    ("Workflow", "transitions"): ("state", "action", "next_state", "allowed"),
}
"""Which columns identify a child row, for child tables Keel writes in part. Frappe replaces a child table as a whole
on save, so columns Keel does not manage (a transition's `send_email`, a state's `message`) would be reset to their
defaults unless copied from the stored row with the same identity."""

_CHILD_SYSTEM = frozenset(
    {"creation", "modified", "modified_by", "owner", "idx", "parent", "parentfield", "parenttype", "doctype",
     "docstatus"}
)  # fmt: skip


def keep_unmanaged_child_columns(
    doctype: str, desired: Mapping[str, JsonValue], stored: Mapping[str, Any]
) -> dict[str, Any]:
    """`desired` with each child row completed by the unmanaged columns (and row name) of its stored counterpart.
    A desired row with no counterpart, or with more than one, is written as given."""
    out: dict[str, Any] = dict(desired)
    for (parent_doctype, field), ident in CHILD_IDENTITY.items():
        if parent_doctype != doctype or not isinstance(desired.get(field), list):
            continue
        have = [cast(dict[str, Any], r) for r in cast(list[Any], stored.get(field) or []) if isinstance(r, dict)]
        rows: list[Any] = []
        for want in cast(list[Any], desired[field]):
            if not isinstance(want, dict):
                rows.append(want)
                continue
            w = cast(dict[str, Any], want)
            twins = [h for h in have if all(h.get(k) == w.get(k) for k in ident)]
            base = {k: v for k, v in twins[0].items() if k not in _CHILD_SYSTEM} if len(twins) == 1 else {}
            rows.append({**base, **w})
        out[field] = rows
    return out
