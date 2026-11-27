"""Negative tests: the probe client must refuse anything that is not the local scratch bench."""

from pathlib import Path

import pytest

from probes.scratch import REPO, SCRATCH_ENV, LiveTargetRefused, ScratchTarget, connect

LIVE_ENV = REPO / "compose" / "live" / ".env"


@pytest.mark.parametrize(
    ("base_url", "site", "env_file", "reason"),
    [
        ("http://127.0.0.1:8080", "harrison.localhost", SCRATCH_ENV, "live port"),
        ("http://127.0.0.1:8081", "scratch-test.localhost", LIVE_ENV, "live credentials"),
        ("http://192.168.1.10:8081", "scratch-test.localhost", SCRATCH_ENV, "non-loopback host"),
        ("http://127.0.0.1", "scratch-test.localhost", SCRATCH_ENV, "default port"),
        ("http://127.0.0.1:8081", "erp.example.com", SCRATCH_ENV, "non-local site"),
        ("http://127.0.0.1:8081", "scratch-test.localhost", Path("/tmp/other.env"), "other credentials"),
    ],
)
def test_refuses_non_scratch_target(base_url: str, site: str, env_file: Path, reason: str) -> None:
    with pytest.raises(LiveTargetRefused):
        ScratchTarget(base_url=base_url, site=site, env_file=env_file).check()


def test_connect_refuses_live_before_any_request() -> None:
    # Port 8080 is the live bench. connect() must raise before opening a connection or reading a password.
    with pytest.raises(LiveTargetRefused):
        connect(site="harrison.localhost", base_url="http://127.0.0.1:8080", env_file=LIVE_ENV)


def test_accepts_scratch_target() -> None:
    ScratchTarget(base_url="http://127.0.0.1:8081", site="scratch-test.localhost", env_file=SCRATCH_ENV).check()
