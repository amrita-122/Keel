"""Which ERPNext sites Keel may talk to in Phase 2: local scratch sites only.

The scratch bench is reachable only through its gateway on 127.0.0.1:8081 (stage 1, T1.7); the live bench is on
8080 and its site is `harrison.localhost`. A target is checked when it is built, so a refused target never reaches
the point where credentials are read or a connection is opened. Live read access arrives with the MCP servers
(Phase 3); live writes only ever happen through `promote_verified_plan` (stage 7). Neither exists here.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from keel_erpnext.errors import TargetRefused

SCRATCH_PORT = 8081
LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
LIVE_SITES = frozenset({"harrison.localhost"})


@dataclass(frozen=True)
class ScratchTarget:
    base_url: str
    site: str

    def __post_init__(self) -> None:
        parts = urlsplit(self.base_url)
        if parts.scheme != "http":
            raise TargetRefused(f"scheme {parts.scheme!r} is not the scratch gateway's http")
        if parts.hostname not in LOOPBACK:
            raise TargetRefused(f"host {parts.hostname!r} is not loopback")
        if parts.port != SCRATCH_PORT:
            raise TargetRefused(f"port {parts.port} is not the scratch gateway ({SCRATCH_PORT})")
        if parts.path not in ("", "/") or parts.query or parts.fragment or parts.username or parts.password:
            raise TargetRefused("base_url must be a bare scheme://host:port")
        if not self.site.endswith(".localhost") or "/" in self.site:
            raise TargetRefused(f"site {self.site!r} is not a local scratch site")
        if self.site in LIVE_SITES:
            raise TargetRefused(f"site {self.site!r} is the live site's name")


def scratch(site: str) -> ScratchTarget:
    return ScratchTarget(base_url=f"http://127.0.0.1:{SCRATCH_PORT}", site=site)
