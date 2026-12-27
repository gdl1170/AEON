"""EPIC G — frozen benchmark: current /ask path vs experimental evidence mode.

Standalone (not collected by pytest: filename does not match test_*.py).
Runs on an ISOLATED copy of the canonical state (SAVE_PATH + AEON_DATA_DIR
re-pointed to a temp dir) so the live canonical/users.json are never written.

Usage (from backend/):
    AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 tests/experimental/benchmark_g.py

Three columns per case:
  - current              : the certified `/ask` path
  - experimental         : `/api/v1/experimental/ask` (validation-aware R12)
  - r12_unfiltered (diag): R12 called directly on the WHOLE graph (read-only),
                           to show what grounding on unverified nodes yields.

Outputs:
    <tmp>/epic_g_benchmark.json   (machine readable, full records)
    stdout                        (human readable comparison table)
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REPO = os.path.dirname(BACKEND)
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cases import CASES  # noqa: E402 — frozen set shared with the tests


def _sha256(path):
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _setup_isolation(tmp):
    os.environ["AEON_PERSISTENCE_POLICY"] = "read_only"
    os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
    os.environ["AEON_DATA_DIR"] = tmp
    sys.path.insert(0, BACKEND)
    sys.path.insert(0, REPO)
    import core.persistence as persistence

    persistence.SAVE_PATH = os.path.join(tmp, "state.json")
    persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    shutil.copyfile(CANONICAL_LIVE, persistence.SAVE_PATH)
    return persistence


def _current_record(resp):
    ct = resp.headers.get("content-type", "")
    b = resp.json() if ct.startswith("application/json") else {}
    return {
        "http": resp.status_code,
        "answer": b.get("answer"),
        "response_mode": b.get("response_mode"),
        "knowledge_status": b.get("knowledge_status"),
        "confidence": b.get("confidence"),
        "external_sources": b.get("external_sources"),
        "processing_path": (b.get("transparency") or {}).get("processing_path"),
    }


def _experimental_record(resp):
    if resp.status_code != 200:
        return {"http": resp.status_code, "detail": resp.text[:200]}
    b = resp.json()
    claims = b.get("claims") or []
    assembled = b.get("assembled") or []
    supported = [c for c in claims if c.get("verification") == "VERIFIED"]
    unsupported = [c for c in claims if c.get("verification") != "VERIFIED"]
    return {
        "http": resp.status_code,
        "mode": b.get("mode_experimental"),
        "status": b.get("status"),
        "answer_mode": b.get("answer_mode"),
        "answer": b.get("answer"),
        "confidence": b.get("confidence"),
        "eligibility": b.get("eligibility"),
        "n_claims": len(claims),
        "n_supported_claims": len(supported),
        "n_unsupported_claims": len(unsupported),
        "n_assembled_evidence": len(assembled),
        "evidence_sources": sorted(
            {e.get("canonical_source") for e in assembled if e.get("canonical_source")}
        ),
        "claims": [
            {
                "id": c.get("id"),
                "statement": c.get("statement"),
                "type": c.get("type"),
                "verification": c.get("verification"),
                "evidence": c.get("evidence"),
            }
            for c in claims
        ],
        "abstained": bool((b.get("abstention") or {}).get("abstain")),
        "abstention_reason": (b.get("abstention") or {}).get("reason"),
        "provenance_coverage": (b.get("provenance") or {}).get("coverage"),
    }


def _r12_diag(question, full_kg):
    """R12 on the WHOLE graph (read-only) — diagnostic only."""
    from core.answer.orchestrator import answer_sync

    r = answer_sync(question=question, kg=full_kg)
    d = r.to_dict()
    claims = d.get("claims") or []
    return {
        "status": d.get("status"),
        "n_claims": len(claims),
        "n_supported_claims": sum(1 for c in claims if c.get("verification") == "VERIFIED"),
        "claims": [
            {
                "statement": c.get("statement"),
                "verification": c.get("verification"),
                "evidence": c.get("evidence"),
            }
            for c in claims
        ],
    }


def run():
    tmp = tempfile.mkdtemp(prefix="aeon_epic_g_bench_")
    canon_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    _setup_isolation(tmp)

    from fastapi.testclient import TestClient

    import main as m

    os.environ["AEON_EXPERIMENTAL_ANSWER"] = "1"

    records = []
    with TestClient(m.app) as client:
        from core.state_manager import get_state

        full_kg = getattr(get_state(), "knowledge_graph", None)

        for case in CASES:
            t0 = time.perf_counter()
            cur = client.post("/api/v1/ask", json={"question": case["question"]})
            cur_ms = round((time.perf_counter() - t0) * 1000, 2)

            t0 = time.perf_counter()
            exp = client.post(
                "/api/v1/experimental/ask", json={"question": case["question"]}
            )
            exp_ms = round((time.perf_counter() - t0) * 1000, 2)

            t0 = time.perf_counter()
            diag = _r12_diag(case["question"], full_kg)
            diag_ms = round((time.perf_counter() - t0) * 1000, 2)

            records.append(
                {
                    "id": case["id"],
                    "question": case["question"],
                    "expect": case["expect"],
                    "reference": case["reference"],
                    "current": {**_current_record(cur), "latency_ms": cur_ms},
                    "experimental": {**_experimental_record(exp), "latency_ms": exp_ms},
                    "r12_unfiltered": {**diag, "latency_ms": diag_ms},
                }
            )

    canon_after = _sha256(CANONICAL_LIVE)
    users_after = _sha256(USER_LIVE)

    report = {
        "gate1_canonical_unchanged": canon_before == canon_after,
        "gate1_users_unchanged": users_before == users_after,
        "canonical_sha256": canon_after,
        "records": records,
    }

    out_path = os.path.join(tmp, "epic_g_benchmark.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    _print_table(records, canon_before == canon_after and users_before == users_after)
    print(f"\n[json] {out_path}")
    return report


def _print_table(records, gate1_ok):
    print("\n" + "=" * 100)
    print("EPIC G — CURRENT /ask   vs   EXPERIMENTAL (validated)   vs   R12 unfiltered")
    print("=" * 100)
    for r in records:
        c, e, d = r["current"], r["experimental"], r["r12_unfiltered"]
        print(f"\n[{r['id']}] ({r['expect']}) {r['question']}")
        print(f"    reference : {r['reference']}")
        print(
            f"    current   : http={c['http']} mode={c.get('response_mode')} "
            f"status={c.get('knowledge_status')} conf={c.get('confidence')} "
            f"path={c.get('processing_path')} extern={c.get('external_sources')} "
            f"({c['latency_ms']}ms)"
        )
        print(f"                answer={ (c.get('answer') or '')[:100]!r}")
        if "status" in e:
            print(
                f"    experiment: http={e['http']} status={e['status']} mode={e['answer_mode']} "
                f"conf={e['confidence']} claims={e['n_claims']} "
                f"(supp={e['n_supported_claims']},unsup={e['n_unsupported_claims']}) "
                f"evid={e['n_assembled_evidence']} abstained={e['abstained']} "
                f"({e['latency_ms']}ms)"
            )
            print(f"                sources={e['evidence_sources']}")
            print(f"                answer={ (e.get('answer') or '')[:100]!r}")
            for cl in e.get("claims", []):
                print(
                    f"                  - {cl['type']:12} {str(cl['statement'])[:60]!r} "
                    f"verify={cl['verification']} evid={cl['evidence']}"
                )
        else:
            print(f"    experiment: http={e['http']} {e.get('detail')}")
        print(f"    r12_unfil.: status={d['status']} claims={d['n_claims']} supp={d['n_supported_claims']} ({d['latency_ms']}ms)")
        for cl in d.get("claims", []):
            print(f"                  ~ {str(cl['statement'])[:60]!r} verify={cl['verification']}")
    print(f"\nGATE1 (canonical + users byte-identical): {'OK' if gate1_ok else 'FAILED'}")


if __name__ == "__main__":
    run()
