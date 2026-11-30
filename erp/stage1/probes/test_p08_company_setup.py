"""P08 / checklist row 8: can company setup for a new client site be automated over the API?

Runs on a brand-new EMPTY ERPNext site on the scratch bench (new_empty_site.sh), never on a clone of live.
Values copy Harrison's wizard answers (config log rows 1-8) under a different company name.
"""

import json
import subprocess
import time
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import pytest

from probes import po
from probes.scratch import connect, record

SITE = "company-probe.localhost"
SCRIPT = Path(__file__).resolve().parents[1] / "new_empty_site.sh"
WIZARD = "/api/method/frappe.desk.page.setup_wizard.setup_wizard.setup_complete"
ARGS = {
    "language": "English",
    "country": "Canada",
    "timezone": "America/Toronto",
    "currency": "CAD",
    "full_name": "Probe Clerk",
    "email": "clerk@probe.example",
    "password": "",
    "company_name": "Probe Town",
    "company_abbr": "PTN",
    "chart_of_accounts": "Standard with Numbers",
    "fy_start_date": "2026-01-01",
    "fy_end_date": "2026-12-31",
    "enable_telemetry": 0,
    "setup_demo": 0,
}
OBS: dict[str, Any] = {}


@pytest.fixture(scope="module")
def empty_site() -> Iterator[httpx.Client]:
    t = time.time()
    subprocess.run([str(SCRIPT), SITE], check=True, capture_output=True, timeout=600)
    OBS["empty_site_seconds"] = round(time.time() - t, 1)
    with closing(connect(site=SITE)) as c:
        yield c
        record(
            "P08",
            8,
            "Whether company setup for a new client site can be automated over the API.",
            "Yes. On an empty ERPNext site, Administrator POSTs the setup wizard's own whitelisted "
            "frappe.desk.page.setup_wizard.setup_wizard.setup_complete with the wizard answers; one call creates "
            "System Settings, the Company with the chosen chart (100 accounts for 'Standard with Numbers'), its two "
            "cost centres and the fiscal year. A second call returns ok and changes nothing. Further companies can be "
            "created with POST /api/resource/Company (chart and cost centres created too).",
            OBS,
            c,
        )


def test_setup_wizard_over_api(empty_site: httpx.Client) -> None:
    a = empty_site
    assert po.get(a, "System Settings", "System Settings")["setup_complete"] == 0 and po.count(a, "Company") == 0
    t = time.time()
    r = a.post(WIZARD, json={"args": json.dumps(ARGS)}, timeout=300)
    secs = round(time.time() - t, 1)
    assert r.status_code == 200 and r.json()["message"] == {"status": "ok"}
    company = po.get(a, "Company", "Probe Town")
    made = {
        "setup_complete": po.get(a, "System Settings", "System Settings")["setup_complete"],
        "company": [company["abbr"], company["default_currency"], company["country"], company["chart_of_accounts"]],
        "accounts": po.count(a, "Account", [["company", "=", "Probe Town"]]),
        "cost_centers": sorted(c["name"] for c in a.get("/api/resource/Cost Center").json()["data"]),
        "fiscal_years": [f["name"] for f in a.get("/api/resource/Fiscal Year").json()["data"]],
        "time_zone": po.get(a, "System Settings", "System Settings")["time_zone"],
    }
    assert made == {
        "setup_complete": 1,
        "company": ["PTN", "CAD", "Canada", "Standard with Numbers"],
        "accounts": 100,
        "cost_centers": ["Main - PTN", "Probe Town - PTN"],
        "fiscal_years": ["2026"],
        "time_zone": "America/Toronto",
    }
    again = a.post(WIZARD, json={"args": json.dumps(ARGS)})
    assert again.json()["message"] == {"status": "ok"} and po.count(a, "Company") == 1
    OBS["setup_complete"] = {"seconds": secs, "created": made, "second_call": "ok, 1 company"}


def test_second_company_over_rest(empty_site: httpx.Client) -> None:
    r = po.result(
        empty_site.post(
            "/api/resource/Company",
            json={
                "company_name": "Second Town",
                "abbr": "STN",
                "default_currency": "CAD",
                "country": "Canada",
                "chart_of_accounts": "Standard with Numbers",
            },
        )
    )
    got = {
        "accounts": po.count(empty_site, "Account", [["company", "=", "Second Town"]]),
        "cost_centers": po.count(empty_site, "Cost Center", [["company", "=", "Second Town"]]),
    }
    assert r.ok and got == {"accounts": 100, "cost_centers": 2}
    OBS["second_company_rest"] = {"http": r.status, **got}
