"""EPIC G — cross-process determinism probe (NOT collected by pytest).

Runs the validation-aware mode on an isolated canonical copy and prints a
digest of the semantic projection (status + claims + evidence ids) for three
cases. Run under several PYTHONHASHSEED values and compare:

    for s in 0 1 42 7 123 987654; do
      PYTHONHASHSEED=$s AEON_PERSISTENCE_POLICY=read_only \
        ./.venv/bin/python3 tests/experimental/determinism_probe.py
    done
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")

QUESTIONS = [
    "cos'è il Python?",
    "cos'è Ultimate Raspberry?",
    "Python supporta la programmazione orientata agli oggetti?",
]


def main():
    tmp = tempfile.mkdtemp(prefix="aeon_epic_g_det_")
    os.environ["AEON_PERSISTENCE_POLICY"] = "read_only"
    os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
    os.environ["AEON_DATA_DIR"] = tmp
    sys.path.insert(0, BACKEND)

    import core.persistence as persistence

    persistence.SAVE_PATH = os.path.join(tmp, "state.json")
    persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    shutil.copyfile(CANONICAL_LIVE, persistence.SAVE_PATH)

    from fastapi.testclient import TestClient

    import main as m

    os.environ["AEON_EXPERIMENTAL_ANSWER"] = "1"
    with TestClient(m.app) as client:
        proj = []
        for q in QUESTIONS:
            b = client.post("/api/v1/experimental/ask", json={"question": q}).json()
            proj.append(
                {
                    "q": q,
                    "status": b.get("status"),
                    "answer": b.get("answer"),
                    "claims": [
                        [c.get("statement"), c.get("verification")]
                        for c in (b.get("claims") or [])
                    ],
                    "evidence": [e.get("claim_id") for e in (b.get("assembled") or [])],
                }
            )
    blob = json.dumps(proj, sort_keys=False, ensure_ascii=False, separators=(",", ":"))
    print("DIGEST", hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16])


if __name__ == "__main__":
    main()
