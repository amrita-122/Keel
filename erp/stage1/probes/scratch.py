"""HTTP client for stage-1 probes. It can only talk to the local SCRATCH bench.

Guard (CLAUDE.md: never run scenario tests against the live site): the target must be loopback,
port 8081 (the scratch gateway), and the password comes only from compose/scratch/.env. Anything
else raises LiveTargetRefused before a request is made. The password is never logged or returned.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

REPO = Path(__file__).resolve().parents[3]
SCRATCH_ENV = REPO / "compose" / "scratch" / ".env"
SCRATCH_PORT = 8081
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
EVIDENCE_DIR = Path(__file__).resolve().parents[1] / "evidence"
TIMEOUT = httpx.Timeout(30.0, connect=5.0)


class LiveTargetRefused(RuntimeError):
    """Raised when a probe is pointed at anything other than the local scratch bench."""


class ProbeError(RuntimeError):
    """An HTTP call failed in a way the probe did not expect (not a finding)."""


@dataclass(frozen=True)
class ScratchTarget:
    base_url: str
    site: str
    env_file: Path

    def check(self) -> None:
        parts = urlsplit(self.base_url)
        if parts.hostname not in LOOPBACK:
            raise LiveTargetRefused(f"host {parts.hostname!r} is not loopback")
        if parts.port != SCRATCH_PORT:
            raise LiveTargetRefused(f"port {parts.port} is not the scratch gateway ({SCRATCH_PORT})")
        if self.env_file.resolve() != SCRATCH_ENV.resolve():
            raise LiveTargetRefused(f"credentials must come from {SCRATCH_ENV}, got {self.env_file}")
        if not self.site.endswith(".localhost"):
            raise LiveTargetRefused(f"site {self.site!r} is not a local site")


def _read_env_value(path: Path, key: str) -> str:
    for line in path.read_text().splitlines():
        if line.startswith(f"{key}="):
            value = line.split("=", 1)[1].strip()
            if not value or value == "change-me":
                raise ProbeError(f"{key} is not set in {path}")
            return value
    raise ProbeError(f"{key} missing from {path}")


def connect(
    site: str = "scratch-test.localhost",
    base_url: str = f"http://127.0.0.1:{SCRATCH_PORT}",
    env_file: Path = SCRATCH_ENV,
) -> httpx.Client:
    """Log in as Administrator on a scratch site and return a session client."""
    target = ScratchTarget(base_url=base_url, site=site, env_file=env_file)
    target.check()
    client = httpx.Client(base_url=base_url, headers={"Host": site}, timeout=TIMEOUT)
    resp = client.post(
        "/api/method/login", data={"usr": "Administrator", "pwd": _read_env_value(env_file, "ADMIN_PASSWORD")}
    )
    if resp.status_code != 200:
        client.close()
        raise ProbeError(f"login to {site} failed: HTTP {resp.status_code}")  # body not echoed: may hold input
    return client


def connect_as(user: str, password: str, site: str, base_url: str = f"http://127.0.0.1:{SCRATCH_PORT}") -> httpx.Client:
    """Log in as a test user on a scratch site (same guard as connect)."""
    ScratchTarget(base_url=base_url, site=site, env_file=SCRATCH_ENV).check()
    client = httpx.Client(base_url=base_url, headers={"Host": site}, timeout=TIMEOUT)
    resp = client.post("/api/method/login", data={"usr": user, "pwd": password})
    if resp.status_code != 200:
        client.close()
        raise ProbeError(f"login as {user} on {site} failed: HTTP {resp.status_code}")
    return client


def versions(client: httpx.Client) -> dict[str, str]:
    resp = client.get("/api/method/frappe.utils.change_log.get_versions")
    resp.raise_for_status()
    return {app: info["version"] for app, info in resp.json()["message"].items()}


def exc_type(resp: httpx.Response) -> str | None:
    """Frappe puts the Python exception class name in `exc_type` on error responses."""
    try:
        return resp.json().get("exc_type")
    except ValueError:
        return None


def record(
    probe_id: str, row: int, question: str, answer: str, observations: dict[str, Any], client: httpx.Client
) -> Path:
    """Write the evidence file for one probe run. No cookies, headers or passwords are stored."""
    EVIDENCE_DIR.mkdir(exist_ok=True)
    out = EVIDENCE_DIR / f"{probe_id}.json"
    out.write_text(
        json.dumps(
            {
                "evidence_id": f"{probe_id}@{dt.datetime.now(dt.UTC).strftime('%Y%m%dT%H%M%SZ')}",
                "checklist_row": row,
                "question": question,
                "answer": answer,
                "site": client.headers["Host"],
                "versions": versions(client),
                "observations": observations,
            },
            indent=2,
        )
        + "\n"
    )
    return out
