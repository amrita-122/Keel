"""Step 2.6 at unit level: an empty site is set up through the setup wizard (plan rule R5) before anything else is
planned. Fake ERPNext models only what was read in the Frappe / ERPNext source (fake_erp.FakeErp._setup)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from fake_erp import SITE, FakeErp  # pyright: ignore[reportImplicitRelativeImport]
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker
from test_apply import approved_spec, make_spec, memory_sessions, obj, ops, run_apply, run_row  # pyright: ignore[reportImplicitRelativeImport]

from keel_config.apply import OutcomeUnknown, save_plan
from keel_config.db import OpState, RunStatus
from keel_config.plan import Action, compute_plan, render
from keel_config.undo import NotReversible, undo_run
from keel_erpnext.mapping import map_requirements, setup_args
from keel_erpnext.reader import ErpReader
from keel_erpnext.rules import SETUP_WIZARD
from keel_spec import requirements_hash
from keel_spec.models import FiscalYear, ImplementationObject, Organization, Requirements, Spec

ORG = {"name": "Testville", "abbreviation": "TV", "country": "Canada", "currency": "CAD"}
CHART = "Standard with Numbers"
COMPANY = obj("erp-company", "Company", {"company_name": "Testville"},
              {"abbr": "TV", "default_currency": "CAD", "country": "Canada", "chart_of_accounts": CHART})  # fmt: skip
FY = obj("fy-2026", "Fiscal Year", {"year": "2026"}, {"year_start_date": "2026-01-01", "year_end_date": "2026-12-31"})
ROLE = obj("role-x", "Role", {"role_name": "X"}, {"desk_access": 1})
OBJS = [COMPANY, FY, ROLE]


def requirements(timezone: str | None = "America/Toronto") -> Requirements:
    years = (
        FiscalYear(id="fy-2027", start=dt.date(2027, 1, 1), end=dt.date(2027, 12, 31)),
        FiscalYear(id="fy-2026", start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31)),
    )
    return Requirements(organization=Organization(**ORG, timezone=timezone), fiscal_years=years)


ARGS = setup_args(requirements())[0]


@pytest.fixture
def sessions() -> Iterator[sessionmaker[Session]]:
    yield from memory_sessions()


@pytest.fixture
def spec(sessions: sessionmaker[Session]) -> Spec:
    return approved_spec(sessions)


def plan_on(erp: FakeErp, spec: Spec, objs: list[ImplementationObject] = OBJS, **kw: Any) -> Any:
    with erp.client() as c:
        return compute_plan(objs, ErpReader(c), site=SITE, requirements_hash=requirements_hash(spec), **kw)


def empty() -> FakeErp:
    erp = FakeErp()
    erp.empty_site()
    return erp


# ---------------------------------------------------------------- spec and mapping


def test_timezone_is_optional_and_must_be_an_iana_name() -> None:
    assert Organization(**ORG).timezone is None
    assert Organization(**ORG, timezone="America/Toronto").timezone == "America/Toronto"
    for bad in ("Toronto", "America/Nowhere", "../etc/passwd", ""):
        with pytest.raises(ValidationError):
            Organization(**ORG, timezone=bad)


def test_setup_args_use_the_earliest_fiscal_year_and_create_no_user() -> None:
    args, gap = setup_args(requirements())
    assert gap == "" and args is not None
    assert (args["fy_start_date"], args["fy_end_date"]) == ("2026-01-01", "2026-12-31")
    assert args["company_name"] == "Testville" and args["company_abbr"] == "TV"
    assert args["timezone"] == "America/Toronto" and args["chart_of_accounts"] == "Standard with Numbers"
    assert not {"email", "full_name", "password"} & set(args)  # no email → the wizard creates no User


def test_setup_args_without_timezone_say_why() -> None:
    args, gap = setup_args(requirements(timezone=None))
    assert args is None and "organization.timezone" in gap
    assert map_requirements(requirements(timezone=None)).setup is None


# ---------------------------------------------------------------- plan rule R5


def test_empty_site_plan_is_the_setup_wizard_alone(spec: Spec) -> None:
    plan = plan_on(empty(), spec, setup=ARGS)
    assert [(i.keel_id, i.action, i.via) for i in plan.items] == [("erp-company", Action.CREATE, SETUP_WIZARD)]
    assert dict(plan.items[0].desired) == ARGS
    assert not plan.blocked
    assert any("setup wizard" in u.reason and not u.blocking for u in plan.unsupported)
    assert "via " + SETUP_WIZARD in render(plan)


def test_empty_site_without_setup_answers_is_blocked(spec: Spec) -> None:
    plan = plan_on(empty(), spec, setup=None, setup_gap="organization.timezone is needed")
    assert plan.blocked
    assert [u.kind for u in plan.unsupported if u.blocking] == ["spec_gap"]
    with pytest.raises(Exception, match="blocked"):
        save_plan(memory_sessions_once(), plan, spec)


def memory_sessions_once() -> sessionmaker[Session]:
    return next(memory_sessions())


def test_set_up_site_without_company_plans_a_plain_insert(spec: Spec) -> None:
    erp = FakeErp()
    erp.add("System Settings", "System Settings", setup_complete=1)
    plan = plan_on(erp, spec, setup=ARGS)
    assert [(i.keel_id, i.action, i.via) for i in plan.items] == [
        ("erp-company", Action.CREATE, None),
        ("fy-2026", Action.CREATE, None),
        ("role-x", Action.CREATE, None),
    ]


def test_existing_company_does_not_read_system_settings(spec: Spec) -> None:
    erp = FakeErp()  # no System Settings record at all: a read would fail with NotFound
    erp.add("Company", "Testville", company_name="Testville", abbr="TV", default_currency="CAD", country="Canada",
            chart_of_accounts="Standard with Numbers")  # fmt: skip
    plan = plan_on(erp, spec, setup=ARGS)
    assert plan.items[0].action is Action.NONE


# ---------------------------------------------------------------- apply


def test_setup_applies_then_the_next_plan_finds_its_objects(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = empty()
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    (op,) = ops(sessions, run_id)
    assert op.state is OpState.APPLIED and op.erp_name == "Testville" and op.via == SETUP_WIZARD
    assert op.after is not None and op.after["timezone"] == "America/Toronto"
    assert op.after["language"] is None  # not read back, and not pretended
    assert erp.writes == [("METHOD", "setup_complete", "Testville")]
    second = plan_on(erp, spec, setup=ARGS)
    assert [(i.keel_id, i.action) for i in second.items] == [
        ("erp-company", Action.NONE),
        ("fy-2026", Action.NONE),
        ("role-x", Action.CREATE),
    ]


def test_site_set_up_since_the_plan_is_a_conflict(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = empty()
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    erp.edit("System Settings", "System Settings", setup_complete=1)  # another session ran the wizard
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    (op,) = ops(sessions, run_id)
    assert op.state is OpState.FAILED and op.error.startswith("conflict:")
    assert erp.writes == []


def test_wizard_ok_without_doing_anything_is_not_success(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = empty()
    erp.wizard_noop = True  # Frappe returns ok when another call holds the wizard's lock
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert "setup_complete is still 0" in ops(sessions, run_id)[0].error


def test_lost_wizard_response_is_resolved_by_reading(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = empty()
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    erp.lose_response.add("METHOD")
    with pytest.raises(OutcomeUnknown):
        run_apply(erp, sessions, run_id, spec)
    assert ops(sessions, run_id)[0].state is OpState.APPLYING
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    assert [w for w in erp.writes if w[1] == "setup_complete"] == [("METHOD", "setup_complete", "Testville")]


def test_resumed_setup_with_other_values_needs_a_human(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = empty()
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    erp.lose_response.add("METHOD")
    with pytest.raises(OutcomeUnknown):
        run_apply(erp, sessions, run_id, spec)
    erp.edit("Company", "Testville", abbr="XX")
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert "company_abbr" in ops(sessions, run_id)[0].error


def test_plain_company_insert_on_an_empty_site_is_refused(sessions: sessionmaker[Session], spec: Spec) -> None:
    """A plan made without the R5 check (e.g. on a set-up site that was then replaced) must not insert a Company
    into a site whose setup is not complete."""
    erp = FakeErp()
    erp.add("System Settings", "System Settings", setup_complete=1)
    run_id = save_plan(sessions, plan_on(erp, spec, [COMPANY]), spec)
    erp.edit("System Settings", "System Settings", setup_complete=0)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.NEEDS_HUMAN
    assert "rule R5" in ops(sessions, run_id)[0].error
    assert erp.writes == [] and not erp.docs["Company"]


def test_setup_wizard_only_for_a_company_create(sessions: sessionmaker[Session], spec: Spec) -> None:
    from keel_config.apply import UnsupportedOperation
    from keel_config.db import Operation

    erp = empty()
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    with sessions.begin() as s:
        row = s.get_one(Operation, ops(sessions, run_id)[0].id)
        row.doctype = "Role"  # a tampered log row must not reach the wizard
    with pytest.raises(UnsupportedOperation):
        run_apply(erp, sessions, run_id, spec)
    assert erp.writes == []


def test_setup_cannot_be_undone(sessions: sessionmaker[Session], spec: Spec) -> None:
    erp = empty()
    run_id = save_plan(sessions, plan_on(erp, spec, setup=ARGS), spec)
    assert run_apply(erp, sessions, run_id, spec) is RunStatus.APPLIED
    with erp.client() as c, pytest.raises(NotReversible, match="setup wizard"):
        undo_run(sessions, run_id, client=c, owner="unit-owner")
    assert run_row(sessions, run_id).status is RunStatus.APPLIED


def test_requirements_hash_covers_timezone() -> None:
    a = make_spec()
    b = a.model_copy(
        update={"requirements": a.requirements.model_copy(
            update={"organization": a.requirements.organization.model_copy(update={"timezone": "America/Toronto"})}
        )}
    )  # fmt: skip
    assert requirements_hash(a) != requirements_hash(b)
