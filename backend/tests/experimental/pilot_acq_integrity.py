"""ACQUISITION INTEGRITY — end-to-end pilot on the REAL public upload path.

Exercises the ordinary production path that reaches ``ConceptLearningEngine``:

    POST /api/v1/files/upload   (web_files.py::_feed_file_to_memory)
        -> process_file_through_pipeline        (aeon_core import engine, KAE)
        -> process_file_through_concept_learning (ConceptLearningEngine)
             -> _extract_entities / _extract_concepts_and_relations
             -> _feed_to_infrastructure -> KG write

It reports, per run, the KG nodes the ConceptLearningEngine added and their
acquisition state, so a baseline run and a fixed run can be compared on the
SAME input and configuration.  Nothing is written to the live canonical: an
EPOCH is a directory holding its own copy of ``state.json`` and
``persistence.SAVE_PATH`` is re-pointed onto it BEFORE ``main`` is imported
(identical pattern to ``pilot_g2_restart.py``).

Usage (from backend/):
    AEON_PERSISTENCE_POLICY=authorised ./.venv/bin/python3 \
        tests/experimental/pilot_acq_integrity.py --epoch <dir> --mode acquire
    AEON_PERSISTENCE_POLICY=read_only  ./.venv/bin/python3 \
        tests/experimental/pilot_acq_integrity.py --epoch <dir> --mode reuse
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(_HERE, "..", ".."))
REPO = os.path.dirname(BACKEND)
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

# ── Frozen benchmark corpus (test artifact, never imported by production) ──
# A small Italian text that simultaneously contains:
#   * a supported factual claim about a named entity (Lucenta / Raft);
#   - a semantically valid single-word concept (proper nouns Raft, Lucenta);
#   - contextual fragments that must NOT become autonomous knowledge
#     (orientata, milioni, linguaggio, programmazione, oggetti);
#   - a multi-word concept (protocollo Raft);
#   - a relation requiring two entities + textual evidence.
ACQ_FILENAME = "acq_integrity_corpus.txt"
ACQ_CORPUS = (
    "Lucenta è un framework di orchestrazione distribuita.\n"
    "Lucenta supporta il protocollo Raft.\n"
    "Lucenta gestisce milioni di transazioni al secondo.\n"
    "Lucenta è orientata agli oggetti.\n"
    "Lucenta usa un linguaggio di programmazione proprietario.\n"
)

# Labels that must NOT become persistent autonomous knowledge.
FRAGMENT_LABELS = [
    "orientata", "milioni", "linguaggio", "programmazione", "oggetti",
    "distribuita", "orchestrazione", "transazioni", "secondo",
]
# Concepts that a correct pipeline may legitimately retain.
VALID_SINGLE = ["Lucenta", "Raft"]


def _sha256(path):
    d = hashlib.sha256()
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


def _node_meta(kg, label):
    n = kg.find_node(label)
    if n is None:
        return None
    return {
        "id": str(n.id),
        "label": n.label,
        "verified": bool(getattr(n, "verified", False)),
        "sources": list(getattr(n, "sources", []) or []),
        "source": getattr(n, "source", None),
        "access_count": int(getattr(n, "access_count", 0) or 0),
        "node_type": getattr(n, "node_type", None),
        "confidence": getattr(n, "confidence", None),
    }


def _edges_of(kg, label):
    n = kg.find_node(label)
    if n is None:
        return []
    try:
        edges = kg.get_edges(str(n.id))
    except Exception:
        edges = []
    out = []
    for e in edges:
        out.append({
            "predicate": getattr(e, "predicate", getattr(e, "relation", None)),
            "confidence": getattr(e, "confidence", None),
            "rules": list(getattr(e, "rules", []) or []),
            "source": getattr(e, "source", None),
        })
    return out


def _kg_labels(kg):
    return {str(getattr(n, "label", "")) for n in kg.nodes.values()}


def run_acquire(epoch):
    canon_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE) if os.path.exists(USER_LIVE) else None

    persistence, state_path = _setup(epoch, "authorised", seed=True)

    from fastapi.testclient import TestClient

    import main as m

    report = {"mode": "acquire", "epoch": epoch}
    with TestClient(m.app) as client:
        from core.state_manager import get_state

        state = get_state()
        kg = state.knowledge_graph
        before = _kg_labels(kg)

        resp = client.post(
            "/api/v1/files/upload?save_to_disk=false",
            files={"file": ("acq_corpus.txt", "\n".join(_CORPUS_LINES).encode("utf-8"),
                            "text/plain")},
        )
        body = resp.json() if resp.status_code == 200 else {}
        report["upload"] = {
            "http": resp.status_code,
            "concept_learning": body.get("concept_learning"),
            "knowledge_pipeline": body.get("knowledge_pipeline"),
        }

        after = _kg_labels(kg)
        new_labels = sorted(after - before)
        report["kg_new_labels_total"] = new_labels
        report["kg_nodes_before"] = len(before)
        report["kg_nodes_after"] = len(after)

        report["cle_nodes"] = []
        report["new_nodes"] = []
        for label in new_labels + VALID_SINGLE:
            meta = _node_meta(kg, label)
            if meta is None:
                continue
            meta["edges"] = _edges_of(kg, label)
            report["new_nodes"].append(meta)
            if meta.get("source") == "concept_learning_engine":
                report["cle_nodes"].append(meta)

        # explicit case verdicts
        case = {}
        for lbl in _CASE_LABELS:
            meta = _node_meta(kg, lbl)
            case[lbl] = None if meta is None else {
                "id": meta["id"], "verified": meta["verified"],
                "sources": meta["sources"], "edges": len(_edges_of(kg, lbl)),
            }
        report["cases"] = case

        # persist to the epoch
        try:
            persistence.mark_dirty("*")
            state.persist(force=True)
        except Exception as exc:
            report["persist_error"] = repr(exc)

    on_disk = json.load(open(state_path, encoding="utf-8"))
    nodes = (on_disk.get("knowledge_graph") or {}).get("nodes") or []
    report["disk"] = {
        "sha256": _sha256(state_path),
        "nodes": len(nodes),
        "edges": len((on_disk.get("knowledge_graph") or {}).get("edges") or []),
        "cle_on_disk": sorted(
            n.get("label") for n in nodes
            if n.get("source") == "concept_learning_engine"
        ),
    }

    report["gate1"] = {
        "canonical_before": canon_before,
        "canonical_after": _sha256(CANONICAL_LIVE),
    }
    report["gate1"]["canonical_unchanged"] = (
        report["gate1"]["canonical_before"] == report["gate1"]["canonical_after"]
    )
    if users_before is not None:
        report["gate1"]["users_unchanged"] = users_before == _sha256(USER_LIVE)
    return report


def _ask(client, question):
    r = client.post("/api/v1/ask", json={"question": question})
    b = r.json() if r.status_code == 200 else {}
    return {
        "http": r.status_code,
        "question": question,
        "answer": b.get("answer"),
        "response_mode": b.get("response_mode"),
        "confidence": b.get("confidence"),
        "external_sources": b.get("external_sources"),
        "processing_path": (b.get("transparency") or {}).get("processing_path"),
    }


def run_reuse(epoch):
    persistence, state_path = _setup(epoch, "read_only", seed=False)
    from fastapi.testclient import TestClient

    import main as m

    report = {"mode": "reuse", "epoch": epoch, "state_sha256": _sha256(state_path)}
    with TestClient(m.app) as client:
        from core.state_manager import get_state

        kg = get_state().knowledge_graph
        report["kg_restored_nodes"] = len(kg.nodes)
        report["cle_restored"] = sorted(
            str(getattr(n, "label", "")) for n in kg.nodes.values()
            if getattr(n, "source", None) == "concept_learning_engine"
        )
        report["ask_positive"] = _ask(client, "cos'è Lucenta?")
        report["ask_negative"] = _ask(client, "cos'è Orovane?")
    return report


_CORPUS_LINES = [
    "Lucenta è un framework di orchestrazione distribuita.",
    "Lucenta supporta il protocollo Raft.",
    "Lucenta gestisce milioni di transazioni al secondo.",
    "Lucenta è orientata agli oggetti.",
    "Il linguaggio di Lucenta è un linguaggio di programmazione.",
]
_CASE_LABELS = [
    "Lucenta", "Raft", "protocollo Raft",
    "linguaggio", "programmazione", "orientata", "oggetti",
    "milioni", "framework", "orchestrazione",
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--epoch", required=True)
    ap.add_argument("--mode", choices=["acquire", "reuse"], required=True)
    args = ap.parse_args(argv)
    if args.mode == "acquire":
        out = run_acquire(args.epoch)
    else:
        out = run_reuse(args.epoch)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
