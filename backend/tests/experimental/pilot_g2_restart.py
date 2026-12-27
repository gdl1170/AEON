"""EPIC G.2 — RESTART-aware end-to-end pilot (real acquisition-quality chain).

Extends `pilot_g2.py` (which proves the chain in ONE process) with the two
acceptance steps that require a *fresh runtime*:

    Step 4  persist -> process dies -> a NEW process rebuilds the runtime from
            the persisted store and the new knowledge is retrievable;
    Step 5  the SAME persisted evidence supports a *differently phrased*
            question on the REAL ``/api/v1/ask` path (the experimental mode is
            left OFF: it must never be the crutch that makes the benchmark
            positive).

Isolation (identical to the certificate probes): an EPOCH is a directory that
holds its own copy of the canonical `state.json`; ``persistence.SAVE_PATH`` is
re-pointed onto that copy BEFORE `main` is imported, so no code path can reach
the live canonical. The acquire phase runs with ``AEON_PERSISTENCE_POLICY=
authorised`` (writing the EPOCH); the reuse phase runs ``read_only``. GATE1
re-hashes the LIVE canonical/users after every phase.

Usage (from backend/):
    AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 \
        tests/experimental/pilot_g2_restart.py --both
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(_HERE, "..", ".."))
REPO = os.path.dirname(BACKEND)
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

sys.path.insert(0, _HERE)

PILOT_QUERY = "cos'è Vantora?"
PILOT_REPHRASINGS = [
    "che cosa è Vantora",
    "Vantora, cos'è?",
]


def _sha256(path):
    import hashlib as _h

    d = _h.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            d.update(chunk)
    return d.hexdigest()


def _setup(epoch, policy, seed):
    os.environ["AEON_PERSISTENCE_POLICY"] = policy
    os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
    os.environ["AEON_DATA_DIR"] = os.path.join(epoch, "data")
    os.makedirs(os.path.join(epoch, "data"), exist_ok=True)
    os.environ.pop("AEON_EXPERIMENTAL_ANSWER", None)
    sys.path.insert(0, BACKEND)
    sys.path.insert(0, REPO)
    import core.persistence as persistence

    state_path = os.path.join(epoch, "state.json")
    persistence.SAVE_PATH = state_path
    persistence._ASSET_DIR = os.path.join(epoch, "state_assets")
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    if seed and not os.path.exists(state_path):
        shutil.copyfile(CANONICAL_LIVE, state_path)
    return persistence, state_path


def _cand_state_counts(store):
    counts = {}
    items = None
    for attr in ("_items", "_candidates", "candidates", "_store"):
        got = getattr(store, attr, None)
        if isinstance(got, dict):
            items = got
            break
    if items is None:
        items = {}
    for c in items.values():
        st = getattr(c, "state", None)
        st = getattr(st, "value", st)
        counts[str(st)] = counts.get(str(st), 0) + 1
    return counts, items


def _node_meta(kg, label):
    n = kg.find_node(label)
    if n is None:
        return None
    return {
        "id": str(n.id),
        "label": n.label,
        "verified": bool(getattr(n, "verified", False)),
        "sources": list(getattr(n, "sources", []) or []),
        "access_count": int(getattr(n, "access_count", 0) or 0),
        "node_type": getattr(n, "node_type", None),
        "confidence": getattr(n, "confidence", None),
        "description": getattr(n, "description", None),
    }


def _edges_of(kg, label):
    n = kg.find_node(label)
    if n is None:
        return []
    out = []
    try:
        edges = kg.get_edges(str(n.id))
    except Exception:
        edges = []
    for e in edges:
        out.append({
            "id": str(getattr(e, "id", "")),
            "src": str(getattr(e, "source_id", getattr(e, "src", ""))),
            "dst": str(getattr(e, "target_id", getattr(e, "dst", ""))),
            "predicate": getattr(e, "predicate", getattr(e, "relation", None)),
            "confidence": getattr(e, "confidence", None),
            "rules": list(getattr(e, "rules", []) or []),
            "source": getattr(e, "source", None),
        })
    return out


def _kg_axis(kg):
    """Recompute the acquisition axes the same way the report does."""
    sig = acq = con = 0
    for n in kg.nodes.values():
        if bool(getattr(n, "verified", False)):
            con += 1
        elif (getattr(n, "sources", None) or []) or (getattr(n, "access_count", 0) or 0) > 0:
            acq += 1
        else:
            sig += 1
    return {"signal": sig, "acquired": acq, "consolidated": con,
            "nodes": len(kg.nodes), "edges": len(kg.edges)}


def run_acquire(epoch):
    canon_before = _sha256(os.path.join("/Users/g_dl/AEON", "backend", "state.json"))
    users_path = os.path.join("/Users/g_dl/AEON", "backend", "data", "users.json")
    users_before = _sha256(users_path) if os.path.exists(users_path) else None

    persistence, state_path = _setup(epoch, "authorised", seed=True)

    from fastapi.testclient import TestClient

    import main as m

    report = {"mode": "acquire", "epoch": epoch, "state_path": state_path}
    with TestClient(m.app) as client:
        from core.state_manager import get_state

        state = get_state()
        kg = state.knowledge_graph
        store = state.acquisition.candidates

        report["kg_before"] = _kg_axis(kg)

        reg = client.post(
            "/api/v1/source-continuum/register",
            json={"origin": "Vantora technical manual 2026", "units": [
                "Vantora è un framework di orchestrazione distribuita.",
                "Vantora supporta l isolamento dei processi.",
                "Vantora usa il protocollo Raft.",
                "Vantora implementa la tolleranza ai guasti.",
                "Vantora espone un interprete deterministico.",
            ]},
        ).json()
        report["register"] = {k: reg.get(k) for k in
                              ("registered", "source_id", "origin", "source_type")}
        sid = reg.get("source_id")
        proc = client.post(
            f"/api/v1/source-continuum/sources/{sid}/process",
            json={"max_units": 5, "reason": "epic g.2 restart pilot"},
        ).json()
        report["process"] = {k: proc.get(k) for k in
                             ("validated", "rejected", "conflicting",
                              "nodes_delta", "knowledge_delta")}

        report["kg_after"] = _kg_axis(kg)
        report["vantora_node"] = _node_meta(kg, "Vantora")
        report["vantora_edges"] = _edges_of(kg, "Vantora")
        counts, items = _cand_state_counts(store)
        report["candidate_states"] = counts

        # provenance of the pilot relations
        pilot_rel = []
        for c in items.values():
            subj = (getattr(c, "subject", "") or "").strip().lower()
            if subj == "vantora":
                st = getattr(c, "state", None)
                st = getattr(st, "value", st)
                pilot_rel.append({
                    "subject": getattr(c, "subject", None),
                    "predicate": getattr(c, "predicate", None),
                    "object": getattr(c, "object", None),
                    "state": str(st),
                    "source": getattr(c, "source", None),
                    "confidence": getattr(c, "confidence", None),
                    "evidence": list(getattr(c, "evidence", []) or [])[:2],
                    "id": getattr(c, "id", None),
                })
        report["pilot_candidate_relations"] = sorted(
            pilot_rel, key=lambda r: (r["subject"], r["predicate"], r["object"]))

        # persist to the epoch
        persistence.mark_dirty("*")
        persisted = False
        try:
            wait = get_state().persist(force=True)
            try:
                if wait:
                    wait.wait(20)
            except Exception:
                pass
            persisted = True
        except Exception as exc:
            report["persist_error"] = repr(exc)

    report["persist_requested"] = persisted

    # verify what landed ON DISK (independent of memory)
    import json as _json
    on_disk = _json.load(open(state_path, encoding="utf-8"))
    kgd = on_disk.get("knowledge_graph") or {}
    nodes = kgd.get("nodes") or []
    labels = [n.get("label") for n in nodes]
    report["disk"] = {
        "sha256": _sha256(state_path),
        "nodes": len(nodes),
        "edges": len(kgd.get("edges") or []),
        "vantora_present": "Vantora" in labels,
        "vantora_node": next((n for n in nodes if n.get("label") == "Vantora"), None),
        "verified_labels": sorted(n.get("label") for n in nodes if n.get("verified")),
    }

    report["gate1"] = {
        "canonical_before": canon_before,
        "canonical_after": _sha256(os.path.join("/Users/g_dl/AEON", "backend", "state.json")),
        "users_before": users_before,
        "users_after": _sha256(users_path) if os.path.exists(users_path) else None,
    }
    report["gate1"]["canonical_unchanged"] = report["gate1"]["canonical_before"] == report["gate1"]["canonical_after"]
    report["gate1"]["users_unchanged"] = report["gate1"]["users_before"] == report["gate1"]["users_after"]
    return report


def _ask(client, question):
    r = client.post("/api/v1/ask", json={"question": question})
    b = r.json() if r.status_code == 200 else {}
    return {
        "http": r.status_code,
        "question": question,
        "answer": b.get("answer"),
        "response_mode": b.get("response_mode"),
        "knowledge_status": b.get("knowledge_status"),
        "confidence": b.get("confidence"),
        "external_sources": b.get("external_sources"),
        "processing_path": (b.get("transparency") or {}).get("processing_path"),
    }


def run_reuse(epoch):
    persistence, state_path = _setup(epoch, "read_only", seed=False)
    from fastapi.testclient import TestClient

    import main as m

    report = {"mode": "reuse", "epoch": epoch,
              "state_sha256_on_disk": _sha256(state_path)}
    with TestClient(m.app) as client:
        from core.state_manager import get_state

        state = get_state()
        kg = state.knowledge_graph
        report["kg_restored"] = _kg_axis(kg)
        report["vantora_node"] = _node_meta(kg, "Vantora")
        report["vantora_edges"] = _edges_of(kg, "Vantora")

        report["ask_primary"] = _ask(client, "cos'è Vantora?")
        report["ask_rephrasings"] = [
            _ask(client, q) for q in PILOT_REPHRASINGS
        ]
        # negative controls: must not fabricate
        report["negative"] = [
            _ask(client, "Python supporta la programmazione orientata agli oggetti?"),
            _ask(client, "cos'è Orovane?"),
        ]

    report["state_sha256_after"] = _sha256(state_path)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--epoch", default=None)
    ap.add_argument("--mode", choices=["acquire", "reuse"], default=None)
    args = ap.parse_args(argv)
    if args.mode == "acquire":
        print(json.dumps(run_acquire(args.epoch), ensure_ascii=False, indent=2))
    elif args.mode == "reuse":
        print(json.dumps(run_reuse(args.epoch), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
