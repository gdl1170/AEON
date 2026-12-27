"""P1 measurement probe — where does ``transparency.processing_path`` come from?

FASE 4 of Runtime Launch Governance. The P1 provenance contract is certified as
runtime-verified with ``processing_path: knowledge_graph`` on the live server,
but a cold-boot isolated runtime was recorded as emitting ``None``. The record
does not say *why*, so this probe measures the three candidate producers
explicitly rather than assuming one:

  A. persisted       — the value is restored from the canonical;
  B. derived         — a router/synthesiser computes it from the evidence it used;
  C. initialised     — a runtime default exists but is not overwritten;
  D. runtime-only    — produced per request, absent from the blob.

Method: copy the canonical, re-point ``SAVE_PATH`` *before* ``main`` is
imported, assert the re-point, then ask the same question the certified P1 used
and read the value both from ``/ask`` and from the blob.
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTION = os.environ.get("AEON_PROBE_QUESTION", "cos'è il Python?")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    source = sys.argv[1]
    # copy    — the certified blob, restored (this is the P1 configuration)
    # absent  — NO state.json at all: a genuine cold boot
    # empty   — a present but invalid state file (fail-closed M7 must refuse it)
    hold_state = sys.argv[2] if len(sys.argv) > 2 else "copy"
    policy = sys.argv[3] if len(sys.argv) > 3 else "authorised"

    sys.path.insert(0, BACKEND)
    sys.path.insert(0, os.path.join(BACKEND, "tests"))
    os.environ.pop("AEON_PERSISTENCE_POLICY", None)
    os.environ["AEON_PERSISTENCE_POLICY"] = policy
    # /ask is behind auth. The loopback dev-bypass is the same seam the certified
    # suite uses (tests/conftest.py); it grants no persistence, only the request.
    os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"

    tmp = tempfile.mkdtemp(prefix="p1_path_")
    target = os.path.join(tmp, "state.json")
    if hold_state == "copy":
        shutil.copy2(source, target)
    elif hold_state == "empty":
        with open(target, "w") as fh:
            fh.write("{}\n")

    import m8_isolation

    m8_isolation.isolate(tmp)

    import core.persistence as persistence

    persistence.SAVE_PATH = target
    persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
    assert persistence.SAVE_PATH == target, "SAVE_PATH was not re-pointed"

    before_sha = sha256(target) if os.path.exists(target) else None

    report = {
        "question": QUESTION,
        "save_path_is_isolated": persistence.SAVE_PATH == target,
        "canonical_before": {
            "exists": os.path.exists(target),
            "sha256": before_sha,
            "size": os.path.getsize(target) if os.path.exists(target) else None,
        },
    }

    # (A) is the value persisted at all? Search the canonical for the key.
    if os.path.exists(target):
        with open(target, "rb") as fh:
            raw = fh.read()
        report["processing_path_in_blob_bytes"] = raw.count(b'"processing_path"')
    else:
        report["processing_path_in_blob_bytes"] = None

    from fastapi.testclient import TestClient

    import main as aeon_main

    with TestClient(aeon_main.app) as client:
        health = client.get("/health").json()
        report["maintenance_mode"] = health.get("maintenance_mode")
        response = client.post("/api/v1/ask", json={"question": QUESTION})
        report["status_code"] = response.status_code
        body = response.json()
        transparency = body.get("transparency") or {}
        report["response_mode"] = body.get("response_mode")
        report["processing_path_transparency"] = transparency.get("processing_path")
        report["answer_excerpt"] = (body.get("answer") or "")[:120]
        report["external_sources"] = body.get("external_sources")
        report["confidence"] = body.get("confidence")
        report["confidence_breakdown"] = body.get("confidence_breakdown")

    report["canonical_after"] = {
        "exists": os.path.exists(target),
        "sha256": sha256(target) if os.path.exists(target) else None,
        "size": os.path.getsize(target) if os.path.exists(target) else None,
    }
    report["canonical_drifted"] = report["canonical_after"]["sha256"] != before_sha

    print("P1_PATH_JSON=" + json.dumps(report, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
