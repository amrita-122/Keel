"""P23 (Phase 2 step 2.4a): can one Budget be checked against a cost centre AND a fund together?

Keel's spec allows a budget with both `department` and `fund`. ERPNext 16.53.0's Budget has one `budget_against`
(DocField options Cost Center / Project; Fund also works, row 4) plus a `fund` Custom Field from the Fund
accounting dimension. This probe stores both on one Budget and checks which spending it counts:
- spending on that cost centre WITH that fund (must be counted for the budget to work at all);
- spending on that cost centre with ANOTHER fund (counted → the fund is ignored; not counted → both are checked);
- spending on ANOTHER cost centre with that fund (counted → the fund is checked on its own).
Fresh clone of live Harrison on the scratch bench (conftest `clone`); nothing touches live.
"""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

CC = po.NO_BUDGET_CC  # no Budget on this cost centre in live Harrison
OTHER_CC = "Probe Other CC - TOH"
FUND, OTHER_FUND = "General Fund", "Probe Other Fund"
LIMIT, SPEND = 1000, 1500  # every single journal entry exceeds the limit on its own
OBS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P23",
        23,
        "Can one Budget be checked against a cost centre and a fund together (budget_against Cost Center plus "
        "the fund dimension field)?",
        ANSWER.get("text", "not reached"),
        OBS,
        admin,
    )


ANSWER: dict[str, str] = {}


@pytest.fixture(scope="module")
def setup(admin: httpx.Client) -> dict[str, Any]:
    if admin.get(f"/api/resource/Fund/{OTHER_FUND}").status_code == 404:
        assert po.result(admin.post("/api/resource/Fund", json={"fund_name": OTHER_FUND})).ok
    if admin.get(f"/api/resource/Cost Center/{OTHER_CC}").status_code == 404:
        r = po.result(
            admin.post(
                "/api/resource/Cost Center",
                json={
                    "cost_center_name": "Probe Other CC",
                    "parent_cost_center": "Town of Harrison - TOH",
                    "company": po.COMPANY,
                    "is_group": 0,
                },
            )
        )
        assert r.ok, (r.exc, r.messages)
    body = {
        "budget_against": "Cost Center",
        "company": po.COMPANY,
        "cost_center": CC,
        "fund": FUND,
        "account": po.EXPENSE,
        "from_fiscal_year": "2026",
        "to_fiscal_year": "2026",
        "budget_amount": LIMIT,
        "applicable_on_booking_actual_expenses": 1,
        "action_if_annual_budget_exceeded": "Stop",
    }
    r = po.result(admin.post("/api/resource/Budget", json=body))
    OBS["insert"] = [r.status, r.exc, r.messages[:1]]
    assert r.ok and r.data, (r.exc, r.messages)
    s = po.result(
        admin.post(
            "/api/method/frappe.client.submit", json={"doc": json.dumps(po.get(admin, "Budget", r.data["name"]))}
        )
    )
    OBS["submit"] = [s.status, s.exc, s.messages[:1]]
    assert s.ok, (s.exc, s.messages)
    b = po.get(admin, "Budget", r.data["name"])
    OBS["stored"] = {k: b.get(k) for k in ("name", "docstatus", "budget_against", "cost_center", "fund")}
    return b


def test_budget_with_cost_centre_and_fund(admin: httpx.Client, setup: dict[str, Any]) -> None:
    assert setup["docstatus"] == 1 and setup["cost_center"] == CC
    assert setup.get("fund") == FUND  # the fund is stored on the cost-centre budget
    same = po.journal_entry(admin, SPEND, CC, fund=FUND)
    other_fund = po.journal_entry(admin, SPEND, CC, fund=OTHER_FUND)
    other_cc = po.journal_entry(admin, SPEND, OTHER_CC, fund=FUND)
    got = {
        "same_cc_same_fund": [same.status, same.exc, same.messages[:1]],
        "same_cc_other_fund": [other_fund.status, other_fund.exc, other_fund.messages[:1]],
        "other_cc_same_fund": [other_cc.status, other_cc.exc, other_cc.messages[:1]],
    }
    OBS["journal_entries"] = got
    blocked = {k: v[1] == "BudgetError" for k, v in got.items()}
    OBS["blocked"] = blocked
    against = {k: v[2][0].split(" is ")[0] if v[2] else "" for k, v in got.items()}
    OBS["message_subjects"] = against
    # Observed 2026-12-06: the one Budget is checked twice, separately: as a cost-centre budget (any fund) and as
    # a fund budget (any cost centre). The limit is not "this cost centre AND this fund".
    assert blocked == {"same_cc_same_fund": True, "same_cc_other_fund": True, "other_cc_same_fund": True}, got
    assert "against Cost Center: " + CC in against["same_cc_other_fund"]
    assert "against Fund " + FUND in against["other_cc_same_fund"]
    ANSWER["text"] = (
        "No. A Budget with budget_against Cost Center and the fund field set is stored and submitted, but ERPNext "
        "checks it as two independent limits: against the cost centre (spending with any fund is counted) and "
        "against the fund (spending on any cost centre is counted). It cannot express 'this cost centre and this "
        "fund together'; setting the fund on a cost-centre budget silently caps the whole fund at that amount."
    )
