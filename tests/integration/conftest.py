"""Integration fixtures: a real ErpClient on a local SCRATCH site. Opt-in: `uv run pytest -m integration`.

Credentials: the scratch Administrator password is read by this code from compose/scratch/.env (the same file the
stage-1 probes use). It is held in a SecretStr, never printed, never written to evidence or logs. The live bench's
.env is never read: the target guard refuses the live port and site name before credentials are touched.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from pydantic import SecretStr
from sqlalchemy.orm import Session, sessionmaker

from keel_config.db import upgrade
from keel_config.settings import KeelDbSettings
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


@pytest.fixture(scope="module")
def sessions() -> Iterator[sessionmaker[Session]]:
    """A throwaway database `keel_it_<hex>` on Keel Postgres, migrated with Alembic and dropped afterwards, so Keel's
    own data is never touched."""
    url = KeelDbSettings().url()  # pyright: ignore[reportCallIssue]
    admin = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    name = f"keel_it_{secrets.token_hex(4)}"
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    engine = sa.create_engine(url.set(database=name))
    try:
        upgrade(engine)
        yield sessionmaker(engine, expire_on_commit=False)
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()
