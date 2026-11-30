"""P03 / stage-1 row 3: is a save rejected when the document's `modified` is stale?

Runs against the local scratch site only (probes.scratch guard). Uses ToDo, so it exercises Frappe's
generic Document.save check. Budget and Workflow are re-checked once Harrison config exists on scratch.
"""

import time
from contextlib import closing

from probes.scratch import connect, exc_type, record

QUESTION = "Whether a save is rejected when the document's modified is stale."


def test_p03_stale_modified_rejected_over_rest() -> None:
    with closing(connect()) as c:
        created = c.post("/api/resource/ToDo", json={"description": "p03 original"})
        created.raise_for_status()
        name, m1 = created.json()["data"]["name"], created.json()["data"]["modified"]
        try:
            time.sleep(1.1)
            # A: a second writer updates WITHOUT sending modified.
            a = c.put(f"/api/resource/ToDo/{name}", json={"description": "p03 second writer"})
            m2 = a.json()["data"]["modified"]

            time.sleep(1.1)
            # B: a writer that read the document before A sends its stale modified.
            b = c.put(f"/api/resource/ToDo/{name}", json={"description": "p03 stale writer", "modified": m1})
            after_b = c.get(f"/api/resource/ToDo/{name}").json()["data"]

            # C: a writer sends the current modified.
            c_resp = c.put(
                f"/api/resource/ToDo/{name}", json={"description": "p03 fresh writer", "modified": after_b["modified"]}
            )

            obs = {
                "doctype": "ToDo",
                "A_update_without_modified": {"status": a.status_code, "modified_changed": m2 != m1},
                "B_update_with_stale_modified": {
                    "status": b.status_code,
                    "exc_type": exc_type(b),
                    "description_after": after_b["description"],
                },
                "C_update_with_current_modified": {"status": c_resp.status_code, "exc_type": exc_type(c_resp)},
            }
            assert a.status_code == 200 and m2 != m1
            assert b.status_code == 417 and exc_type(b) == "TimestampMismatchError"
            assert after_b["description"] == "p03 second writer"  # B changed nothing
            assert c_resp.status_code == 200
            record(
                "P03",
                3,
                QUESTION,
                "Yes, when the client sends it: PUT /api/resource with a stale `modified` is rejected "
                "(HTTP 417, TimestampMismatchError) and nothing is changed. A PUT that omits `modified` is "
                "accepted (last write wins), so compare-and-set only works if Keel always sends `modified`.",
                obs,
                c,
            )
        finally:
            c.delete(f"/api/resource/ToDo/{name}")
