"""Integration fixtures: a real ErpClient on a local SCRATCH site. Opt-in: `uv run pytest -m integration`.

Credentials: the scratch Administrator password is read by this code from compose/scratch/.env (the same file the
stage-1 probes use). It is held in a SecretStr, never printed, never written to evidence or logs. The live bench's
.env is never read: the target guard refuses the live port and site name before credentials are touched.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from keel_erpnext import ErpClient, PasswordAuth, scratch

REPO = Path(__file__).resolve().parents[2]
SCRATCH_ENV = REPO / "compose" / "scratch" / ".env"
SITE = "scratch-test.localhost"


def _scratch_password() -> SecretStr:
    for line in SCRATCH_ENV.read_text().splitlines():
        if line.startswith("ADMIN_PASSWORD="):
            value = line.split("=", 1)[1].strip()
            if value and value != "change-me":
                return SecretStr(value)
    raise RuntimeError(f"ADMIN_PASSWORD is not set in {SCRATCH_ENV}")


@pytest.fixture(scope="session")
def erp() -> Iterator[ErpClient]:
    target = scratch(SITE)  # guard first
    try:
        httpx.get(f"{target.base_url}/api/method/ping", headers={"Host": SITE}, timeout=5).raise_for_status()
    except httpx.HTTPError as e:
        pytest.fail(f"scratch bench not reachable ({type(e).__name__}); start it with compose/bench.sh scratch up -d")
    with ErpClient(target, PasswordAuth("Administrator", _scratch_password())) as client:
        yield client
