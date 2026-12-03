"""Stage-1 probe P18: peak memory of both ERPNext benches + Postgres/pgvector + a Keel PLACEHOLDER under probe load.

    cd erp/stage1 && uv run python measure_peak_memory.py

Starts two throwaway containers with no published ports: pgvector (digest-pinned, a stand-in, not the project's
stage pin) and a python:3.13-slim container that only sleeps. Keel does not exist yet, so the placeholder's memory
says nothing about Keel's real footprint. Then runs the full probe suite (fresh clone + all tests) as the load,
samples `docker stats` about once a second, writes evidence/P18.json and removes both containers. The Postgres
password is random, held in this process only and passed to docker by environment name, never on a command line.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PG = "pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd"  # 0.8.7-pg17, arm64
PY = "python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7"  # 3.13-slim, arm64
NAMES = ("keel-p18-postgres", "keel-p18-keel-placeholder")
UNITS = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}


def mib(s: str) -> float:
    m = re.fullmatch(r"([\d.]+)\s*([KMG]i?B|B)", s.strip())
    if not m:
        raise ValueError(f"unparsed memory value {s!r}")
    return (
        float(m.group(1)) * UNITS[m.group(2).replace("KB", "KiB").replace("MB", "MiB").replace("GB", "GiB")] / 1024**2
    )


def sample() -> dict[str, float]:
    out = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.MemUsage}}"],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout
    return {
        n: mib(u.split("/")[0])
        for n, u in (line.split("\t") for line in out.strip().splitlines())
        if n.startswith("keel-")
    }


def main() -> None:
    env = dict(os.environ, POSTGRES_PASSWORD=secrets.token_urlsafe(24))
    for n in NAMES:
        subprocess.run(["docker", "rm", "-f", n], check=False, capture_output=True, timeout=60)
    subprocess.run(
        ["docker", "run", "-d", "--name", NAMES[0], "-e", "POSTGRES_PASSWORD", PG],
        check=True,
        capture_output=True,
        env=env,
        timeout=120,
    )
    subprocess.run(
        ["docker", "run", "-d", "--name", NAMES[1], PY, "python", "-c", "import time; time.sleep(86400)"],
        check=True,
        capture_output=True,
        timeout=120,
    )
    try:
        time.sleep(10)
        idle = sample()
        samples: list[dict[str, float]] = []
        stop = threading.Event()

        def loop() -> None:
            while not stop.is_set():
                samples.append(sample())
                time.sleep(1)

        th = threading.Thread(target=loop, daemon=True)
        th.start()
        t0 = time.time()
        tests = subprocess.run(
            ["uv", "run", "pytest", "-q"], check=False, cwd=HERE, capture_output=True, text=True, timeout=1200
        )
        load_s = round(time.time() - t0, 1)
        stop.set()
        th.join(timeout=90)
    finally:
        for n in NAMES:
            subprocess.run(["docker", "rm", "-f", n], check=False, capture_output=True, timeout=60)
    total = [sum(s.values()) for s in samples]
    peak_i = max(range(len(total)), key=total.__getitem__)
    per_peak = {n: round(max(s.get(n, 0.0) for s in samples)) for n in sorted(samples[peak_i])}
    info = subprocess.run(
        ["docker", "info", "--format", "{{.MemTotal}}"], check=False, capture_output=True, text=True, timeout=30
    )
    ev = {
        "evidence_id": f"P18@{dt.datetime.now(dt.UTC).strftime('%Y%m%dT%H%M%SZ')}",
        "checklist_row": 18,
        "question": "Peak memory with ERPNext, one scratch site, Postgres and Keel running together.",
        "keel": "PLACEHOLDER container (python sleep). Keel does not exist yet; its real memory is not measured.",
        "postgres": "pgvector 0.8.7-pg17, default settings, empty database",
        "scratch_sites": "harrison-probe (re-cloned by the load) and scratch-test",
        "load": "uv run pytest -q (fresh clone of live + all probes)",
        "load_result": tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr[-300:],
        "load_seconds": load_s,
        "samples": len(samples),
        "docker_mem_total_gib": round(int(info.stdout.strip()) / 1024**3, 2) if info.returncode == 0 else None,
        "idle_total_mib": round(sum(idle.values())),
        "peak_total_mib": round(total[peak_i]),
        "peak_per_container_mib_at_peak_sample": {n: round(v) for n, v in sorted(samples[peak_i].items())},
        "max_per_container_mib_any_sample": per_peak,
    }
    (HERE / "evidence" / "P18.json").write_text(json.dumps(ev, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: ev[k]
                for k in (
                    "load_result",
                    "load_seconds",
                    "samples",
                    "docker_mem_total_gib",
                    "idle_total_mib",
                    "peak_total_mib",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
