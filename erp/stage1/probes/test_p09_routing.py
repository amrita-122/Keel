"""P09 / checklist row 9 / scenario S2: amount routing of the live 'PO order' workflow on a fresh clone.

Below 5000 -> Purchase Manager (dept.head); 5000 and above -> Accounts Manager (finance). A wrong-tier approver
is refused with 417 'Not a valid Workflow Action' because get_transitions filters by role and condition.
"""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import record

OBS: dict[str, Any] = {}


@pytest.fixture(scope="module", autouse=True)
def evidence(admin: httpx.Client) -> Iterator[None]:
    yield
    record(
        "P09",
        9,
        "Which approval shapes Workflow supports natively (amount conditions, parallel approvers).",
        "Amount conditions route as configured: 4999.99 and 3000 -> Purchase Manager only; 5000 (inclusive) and "
        "6000 -> Accounts Manager only; the wrong tier gets 417 'Not a valid Workflow Action'. One transition has "
        "one allowed role, so parallel or multi-approver sign-off is not native (not probed further).",
        OBS,
        admin,
    )


@pytest.mark.parametrize(
    ("amount", "wrong", "right"),
    [(3000, "finance", "head"), (4999.99, "finance", "head"), (5000, "head", "finance"), (6000, "head", "finance")],
)
def test_po_routes_by_amount(admin, cfg_users, amount: float, wrong: str, right: str) -> None:
    u, item, sup = cfg_users
    name = po.pending_po(u["requester"], admin, item, sup, amount)
    bad = po.act(u[wrong], admin, name, "Approve")
    assert (bad.status, bad.exc, bad.messages) == (417, "WorkflowTransitionError", ["Not a valid Workflow Action"])
    assert po.state(admin, name)[:2] == ("Pending", 0)
    good = po.act(u[right], admin, name, "Approve")
    assert good.ok and po.state(admin, name) == ("Approved", 1, amount)
    OBS[str(amount)] = {f"{wrong} (wrong tier)": [bad.status, bad.exc], f"{right}": good.status}
