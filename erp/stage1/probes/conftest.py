"""Shared fixtures. The `clone` fixture makes a FRESH clone of live Harrison on the scratch bench per run."""

import secrets
import subprocess
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from probes.scratch import connect, connect_as

CLONE = "harrison-probe.localhost"
SCRIPT = Path(__file__).resolve().parents[1] / "clone_live_to_scratch.sh"
USERS = {
    "requester": "requester@harrison.example",
    "head": "dept.head@harrison.example",
    "finance": "finance@harrison.example",
}


@pytest.fixture(scope="session")
def clone() -> str:
    subprocess.run([str(SCRIPT), CLONE], check=True, capture_output=True, timeout=600)
    return CLONE


@pytest.fixture(scope="session")
def admin(clone: str) -> Iterator[httpx.Client]:
    with closing(connect(site=clone)) as c:
        yield c


@pytest.fixture(scope="session")
def users(admin: httpx.Client, clone: str) -> Iterator[dict[str, httpx.Client]]:
    """Give each test user a random password on the clone only (held in memory, never written) and log in."""
    clients: dict[str, httpx.Client] = {}
    for key, email in USERS.items():
        pw = secrets.token_urlsafe(18)
        r = admin.put(f"/api/resource/User/{email}", json={"new_password": pw})
        r.raise_for_status()
        clients[key] = connect_as(email, pw, clone)
    yield clients
    for c in clients.values():
        c.close()


@pytest.fixture(scope="session")
def masters(admin: httpx.Client) -> dict[str, str]:
    """Minimal supplier and non-stock item on the clone, so purchase orders can be created."""

    def ensure(doctype: str, name: str, body: dict) -> None:
        if admin.get(f"/api/resource/{doctype}/{name}").status_code == 404:
            admin.post(f"/api/resource/{doctype}", json=body).raise_for_status()

    ensure("Supplier", "Probe Supplier", {"supplier_name": "Probe Supplier", "supplier_group": "All Supplier Groups"})
    ensure(
        "Item",
        "PROBE-SVC",
        {
            "item_code": "PROBE-SVC",
            "item_name": "Probe service",
            "item_group": "All Item Groups",
            "is_stock_item": 0,
            "stock_uom": "Nos",
        },
    )
    return {"supplier": "Probe Supplier", "item": "PROBE-SVC"}


@pytest.fixture(scope="session")
def cfg_users(users: dict[str, httpx.Client], masters: dict[str, str]) -> tuple[dict[str, httpx.Client], str, str]:
    """(user clients, item, supplier) for PO probes."""
    return users, masters["item"], masters["supplier"]
