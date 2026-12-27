"""EPIC G.2 — controlled pilot: acquisition-quality chain on the REAL path.

Standalone (not collected by pytest: filename does not match test_*.py).

Demonstrates the chain
    source -> extraction -> candidate -> validation -> isolated acquisition
    -> verifiable knowledge -> retrieval -> correct evidenced answer
in ONE isolated epoch, comparing BEFORE and AFTER a single real acquisition
registered through the REAL `/api/v1/source-continuum` route with the DEFAULT
`source_type="document"` (the label the demonstrated root cause mis-scored).

Never boots `main()` with SAVE_PATH on the live file: the epoch is a COPY of the
canonical in a temp dir. No node is inserted directly, no `verified` is forced,
no event is fabricated, no threshold is touched.

Usage (from backend/):
    AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 tests/experimental/pilot_g2.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(_HERE, "..", ".."))
REPO = os.path.dirname(BACKEND)
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

sys.path.insert(0, _HERE)
from pilot_g2_cases import (  # noqa: E402
    CASES,
    PILOT_CONCEPT,
    PILOT_CORPUS,
    PILOT_ORIGIN,
    PILOT_RELATIONS,
)


def _sha256(path):
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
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
    ev_sources = set()
    for e in assembled:
        for p in (e.get("provenance") or []):
            if p:
                ev_sources.add(str(p))
        if e.get("source"):
            ev_sources.add(str(e.get("source")))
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
        "evidence_sources": sorted(ev_sources),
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
        "abstention_reason": (b.get("abstention") or {}).get("reasons"),
        "provenance_coverage": (b.get("provenance") or {}).get("coverage"),
    }


def run():
    tmp = tempfile.mkdtemp(prefix="aeon_g2_pilot_")
    canon_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    _setup_isolation(tmp)

    from fastapi.testclient import TestClient

    import main as m

    os.environ["AEON_EXPERIMENTAL_ANSWER"] = "1"

    report = {
        "epoch": tmp,
        "origin": PILOT_ORIGIN,
        "source_type": "document (default)",
        "cases": [],
    }
    with TestClient(m.app) as client:
        from core.state_manager import get_state

        state = get_state()
        kg = state.knowledge_graph
        store = state.acquisition.candidates

        def kg_snap():
            return {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        def verified_labels():
            return sorted((n.label or "") for n in kg.nodes.values()
                          if bool(getattr(n, "verified", False)))

        def candidates():
            v = None
            for attr in ("_items", "_candidates", "candidates", "_store"):
                got = getattr(store, attr, None)
                if isinstance(got, dict):
                    v = got
                    break
            if v is None:
                v = getattr(store, "_store", {}) or {}
            rows = []
            for cand in v.values():
                d = cand if isinstance(cand, dict) else getattr(cand,
                                                                "__dict__", {})
                rows.append({
                    "subject": d.get("subject"),
                    "predicate": d.get("predicate"),
                    "object": d.get("object"),
                    "source": d.get("source"),
                    "state": d.get("state"),
                    "reliability": d.get("source_reliability"),
                    "confidence": round(float(d.get("confidence") or 0.0), 4),
                })
            return rows

        def pilot_candidates(rows):
            want = {(s.lower(), p, o.lower()) for s, p, o in PILOT_RELATIONS}
            out = []
            for r in rows:
                key = ((r["subject"] or "").lower(), r["predicate"],
                       (r["object"] or "").lower())
                if key in want:
                    out.append(r)
            return out

        def ask_pair(q):
            cur = _current_record(
                client.post("/api/v1/ask", json={"question": q}))
            exp = _experimental_record(
                client.post("/api/v1/experimental/ask", json={"question": q}))
            return {"current": cur, "experimental": exp}

        # ---------------- BEFORE ----------------
        report["kg_before"] = kg_snap()
        report["verified_before"] = verified_labels()
        report["concept_absent_before"] = kg.find_node(PILOT_CONCEPT) is None
        for case in CASES:
            report["cases"].append({
                "id": case["id"],
                "question": case["question"],
                "expect": case["expect"],
                "reference": case["reference"],
                "before": ask_pair(case["question"]),
            })

        # ---------------- ACQUIRE (real route, DEFAULT source_type) ----------
        t0 = time.perf_counter()
        reg = client.post(
            "/api/v1/source-continuum/register",
            json={"origin": PILOT_ORIGIN, "units": PILOT_CORPUS},
        ).json()
        report["register"] = reg
        sid = reg.get("source_id")
        proc = client.post(
            f"/api/v1/source-continuum/sources/{sid}/process",
            json={"max_units": len(PILOT_CORPUS),
                  "reason": "epic g.2 pilot"},
        ).json()
        report["process"] = proc
        report["acquire_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        # ---------------- AFTER ----------------
        report["kg_after"] = kg_snap()
        report["verified_after"] = verified_labels()
        node = kg.find_node(PILOT_CONCEPT)
        report["pilot_node"] = None if node is None else {
            "label": node.label,
            "verified": bool(getattr(node, "verified", False)),
            "node_type": getattr(node, "node_type", None),
            "sources": bool(getattr(node, "sources", None)),
        }
        report["pilot_candidates"] = pilot_candidates(candidates())
        for rec in report["cases"]:
            rec["after"] = ask_pair(rec["question"])

    canon_after = _sha256(CANONICAL_LIVE)
    users_after = _sha256(USER_LIVE)
    report["gate1"] = {
        "canonical_before": canon_before,
        "canonical_after": canon_after,
        "canonical_unchanged": canon_before == canon_after,
        "users_unchanged": users_before == users_after,
    }

    out_path = os.path.join(tmp, "pilot_g2.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)

    _print(report)
    print(f"\n[json] {out_path}")
    return report


def _print(report):
    print("\n" + "=" * 100)
    print("EPIC G.2 — PILOT: acquisition-quality chain (real source-continuum path)")
    print("=" * 100)
    reg = report.get("register") or {}
    proc = report.get("process") or {}
    print(f"source   : {report['origin']!r} type={report['source_type']} "
          f"id={reg.get('source_id')}")
    print(f"process  : validated={proc.get('validated')} "
          f"rejected={proc.get('rejected')} conflicting={proc.get('conflicting')} "
          f"nodes_delta={proc.get('nodes_delta')} knowledge_delta="
          f"{proc.get('knowledge_delta')}")
    print(f"kg       : {report['kg_before']} -> {report['kg_after']}")
    print(f"concept  : {report.get('pilot_node')}")
    print("candidates (pilot relations):")
    for c in report.get("pilot_candidates", []):
        print(f"   {c['subject']} {c['predicate']} {c['object']} "
              f"state={c['state']} rel={c['reliability']} conf={c['confidence']}")
    print(f"verified : {report['verified_before']} -> {report['verified_after']}")
    for rec in report["cases"]:
        b = rec["before"]
        a = rec["after"]
        print(f"\n[{rec['id']}] ({rec['expect']}) {rec['question']}")
        print(f"    before  /ask      : mode={b['current'].get('response_mode')} "
              f"status={b['current'].get('knowledge_status')} "
              f"path={b['current'].get('processing_path')}")
        print(f"            /experim. : status={b['experimental'].get('status')} "
              f"claims={b['experimental'].get('n_claims')} "
              f"abstained={b['experimental'].get('abstained')}")
        print(f"    after   /ask      : mode={a['current'].get('response_mode')} "
              f"status={a['current'].get('knowledge_status')} "
              f"path={a['current'].get('processing_path')}")
        print(f"            /experim. : status={a['experimental'].get('status')} "
              f"claims={a['experimental'].get('n_claims')} "
              f"abstained={a['experimental'].get('abstained')} "
              f"reason={a['experimental'].get('abstention_reason')}")
        stmts = [c.get("statement") for c in
                 (a["experimental"].get("claims") or [])]
        for s in stmts:
            print(f"                 - {str(s)[:70]!r}")
    g = report["gate1"]
    print(f"\nGATE1 canonical={g['canonical_unchanged']} users={g['users_unchanged']}")


if __name__ == "__main__":
    run()
