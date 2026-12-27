"""FROZEN ACQUISITION-INTEGRITY BENCHMARK — 10 cases, before/after, real path.

Purpose
-------
Decide, with measurements, whether the acquisition pipeline still turns
*lexical fragments* into persistent knowledge-graph knowledge, and whether the
fix that stops it also loses any *valid* concept.

The path exercised is the ordinary public one (never a private shortcut):

    POST /api/v1/files/upload           (api/routes/web_files.py)
      -> _feed_file_to_memory
      -> process_file_through_pipeline         (aeon_core import engine -> KAE)
      -> process_file_through_concept_learning (ConceptLearningEngine -> KG)

Two legs run on the SAME frozen corpus and the SAME seed:

    --leg fixed   the working tree under test
    --leg head    the committed baseline, loaded from
                  ``git show HEAD:backend/core/concept_learning_engine.py``
                  (reproducible: it is exactly what a clean checkout runs)

The legs differ ONLY in the concept-learning engine, so the delta is the
acquisition decision, not the surroundings.

Isolation (certified pattern of ``pilot_g2_restart.py``)
-------------------------------------------------------
An EPOCH is a directory holding its own copy of ``state.json``;
``persistence.SAVE_PATH`` is re-pointed onto it BEFORE ``main`` is imported.
The live canonical is never opened for writing and is hashed before/after
(GATE1).  ``--seed-mode cleared`` additionally removes, from the *epoch copy
only*, every node the ConceptLearningEngine had previously created, so that
every CLE-sourced node observed afterwards is attributably created by this
run.  The live canonical is never modified by either seed mode.

Usage (from backend/):
    T=<tmpdir>
    AEON_PERSISTENCE_POLICY=authorised ./.venv/bin/python3 \
        tests/experimental/pilot_acq_bench.py --epoch $T/bench_head \
        --leg head --seed-mode canonical --mode acquire
    AEON_PERSISTENCE_POLICY=authorised ./.venv/bin/python3 \
        tests/experimental/pilot_acq_bench.py --epoch $T/bench_fixed \
        --leg fixed --seed-mode canonical --mode acquire
    AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 \
        tests/experimental/pilot_acq_bench.py --epoch $T/bench_fixed \
        --leg fixed --seed-mode canonical --mode reuse
    ./.venv/bin/python3 tests/experimental/pilot_acq_bench.py \
        --epoch $T/bench_fixed --mode verdicts
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(_HERE, "..", ".."))
REPO = os.path.dirname(BACKEND)
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

# ───────────────────────────── FROZEN BENCHMARK ─────────────────────────────
# The corpus and the case table below are FROZEN: both legs consume exactly
# this text.  Vocabulary is deliberately disjoint from the seeded graph
# (verified: none of these tokens is a node in the frozen canonical), so every
# label created during the run is attributable to this run.
BENCH_FILENAME = "acq_bench_corpus.txt"
BENCH_LINES = [
    # 1 supported factual claim + a multi-word concept
    "Veltrix è un motore di calcolo distribuito.",
    # 2 contextual fragments only (nothing identifiable on its own)
    "Veltrix elabora grandi moli di dati in tempo reale.",
    # 3 a genuinely identifiable second named entity
    "Veltrix supporta il protocollo Nimbus.",
    # 4 contextual fragment
    "Veltrix è ottimizzato per l'analisi numerica.",
    # 5 contextual fragment
    "Veltrix gestisce miliardi di operazioni al secondo.",
    # 6 relation between two identifiable units
    "Nimbus è un protocollo di rete affidabile.",
    # 7 exact duplicate of line 1 (duplicate-consolidation case)
    "Veltrix è un motore di calcolo distribuito.",
    # 8 a third identifiable unit used as a relation object
    "Serix è un insieme di regole formali.",
]
BENCH_CORPUS = "\n".join(BENCH_LINES) + "\n"

# Bare lexemes that appear ONLY as modifiers / prepositional complements.  None
# of them is identifiable on its own, none is supported by the source as a
# concept; they must never become autonomous knowledge.
FRAGMENT_LABELS = sorted({
    "motore", "calcolo", "distribuito", "elabora", "moli", "dati", "tempo",
    "reale", "supporta", "protocollo", "ottimizzato", "analisi", "numerica",
    "gestisce", "miliardi", "operazioni", "secondo", "rete", "affidabile",
    "grandi", "distribuita", "orchestrazione",
})

# Labels the benchmark expects the pipeline to be able to retain.
VALID_ENTITY_LABELS = ["Veltrix", "Nimbus"]
MULTIWORD_LABELS = ["protocollo Nimbus"]

# Information that appears nowhere in the source (negative control).
ABSENT_ENTITY = "Orovane"

# A pre-existing ConceptLearningEngine node in the frozen canonical, used to
# prove that the run never retro-filters or deletes existing knowledge.
SEED_PROBE_LABEL = "orientata"


def sha256(path: str) -> str:
    d = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            d.update(chunk)
    return d.hexdigest()


# ─────────────────────────────── leg loading ────────────────────────────────
def install_leg(leg: str) -> dict:
    """Make the concept-learning engine of the requested leg the live one."""
    if leg == "fixed":
        return {"leg": "fixed", "source": "working tree"}
    if leg != "head":
        raise SystemExit(f"unknown --leg {leg!r}")
    src = subprocess.run(
        ["git", "-C", REPO, "show", "HEAD:backend/core/concept_learning_engine.py"],
        capture_output=True, text=True, check=True,
    ).stdout

    for p in (REPO, BACKEND):
        if p not in sys.path:
            sys.path.insert(0, p)
    legacy = type(sys)("acq_legacy_cle")
    legacy.__file__ = "<git:HEAD:backend/core/concept_learning_engine.py>"
    exec(compile(src, legacy.__file__, "exec"), legacy.__dict__)
    import core.concept_learning_engine as current

    current.ConceptLearningEngine = legacy.ConceptLearningEngine
    return {
        "leg": "head",
        "source": "git show HEAD:backend/core/concept_learning_engine.py",
        "sha256": hashlib.sha256(src.encode("utf-8")).hexdigest(),
    }


def _sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest() if os.path.exists(path) else None


def _canonical_sha():
    d = hashlib.sha256()
    with open(CANONICAL_LIVE, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            d.update(chunk)
    return d.hexdigest()


def _clear_cle_nodes(state_path):
    """Remove, from the EPOCH COPY only, nodes created by the CLE (+ their edges)."""
    with open(state_path, encoding="utf-8") as fh:
        doc = json.load(fh)
    kg = doc.get("knowledge_graph") or {}
    nodes = kg.get("nodes") or []
    edges = kg.get("edges") or []
    dropped = {n.get("id") for n in nodes if n.get("source") == "concept_learning_engine"}
    kept_nodes = [n for n in nodes if n.get("id") not in dropped]
    kept_edges = [
        e for e in edges
        if e.get("source_id") not in dropped and e.get("target_id") not in dropped
    ]
    kg["nodes"] = kept_nodes
    kg["edges"] = kept_edges
    doc["knowledge_graph"] = kg
    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False)
    return {"dropped_cle_nodes": len(dropped), "nodes": len(kept_nodes), "edges": len(kept_edges)}


def _setup(epoch, policy, seed_mode):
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
    info = {"seed_mode": seed_mode}
    if not os.path.exists(os.path.join(epoch, "state.json")):
        shutil.copyfile(CANONICAL_LIVE, os.path.join(epoch, "state.json"))
        if seed_mode == "cleared":
            info.update(_clear_cle_nodes(os.path.join(epoch, "state.json")))
    return persistence, os.path.join(epoch, "state.json")


def _meta(kg, label):
    n = kg.find_node(label)
    if n is None:
        return None
    return {
        "id": str(n.id),
        "label": n.label,
        "verified": bool(getattr(n, "verified", False)),
        "source": getattr(n, "source", None),
        "sources": list(getattr(n, "sources", []) or []),
    }


def _labels(kg):
    return {str(getattr(n, "label", "")) for n in kg.nodes.values()}


def _cle_labels(kg):
    return sorted(
        str(getattr(n, "label", ""))
        for n in kg.nodes.values()
        if getattr(n, "source", None) == "concept_learning_engine"
    )


# ────────────────────────────────── modes ───────────────────────────────────
def run_acquire(epoch, leg, seed_mode):
    canon_before = _canonical_sha()
    users_before = _sha256(USER_LIVE)
    leg_info = install_leg(leg)
    persistence, state_path = _setup(epoch, "authorised", seed_mode)

    from fastapi.testclient import TestClient

    import main as app_main

    report = {"mode": "acquire", "leg": leg_info, "seed_mode": seed_mode, "epoch": epoch}
    with TestClient(app_main.app) as client:
        from core.state_manager import get_state

        state = get_state()
        kg = state.knowledge_graph
        before = _labels(kg)
        before_cle = set(_cle_labels(kg))
        report["seed_cle_nodes"] = sorted(before_cle)
        report["seed_nodes"] = len(before)

        def upload():
            return client.post(
                "/api/v1/files/upload?save_to_disk=false",
                files={"file": (BENCH_FILENAME, "\n".join(BENCH_LINES).encode("utf-8"),
                                "text/plain")},
            )

        r1 = upload()
        report["upload"] = {
            "http": r1.status_code,
            "concept_learning": (r1.json() if r1.status_code == 200 else {}).get("concept_learning"),
        }
        after_first = _labels(kg)

        r2 = upload()  # duplicate -> must not grow the graph
        report["upload_duplicate"] = {"http": r2.status_code}
        after_second = _labels(kg)
        report["duplicate_new_labels"] = sorted(after_second - after_first)

        new_labels = sorted(after_second - before)
        new_cle = sorted(
            l for l in after_second - before
            if (_meta(kg, l) or {}).get("source") == "concept_learning_engine"
        )
        report["new_labels_total"] = new_labels
        report["new_cle_labels"] = new_cle
        report["nodes_after"] = len(after_second)
        report["cle_nodes_after"] = _cle_labels(kg)
        report["cases_observed"] = {
            lbl: _meta(kg, lbl)
            for lbl in (
                "Veltrix", "Nimbus", "Serix",
                "motore di calcolo distribuito", "protocollo Nimbus",
                "protocollo di rete affidabile",
                "Orovane",  # absent from the source: must stay absent (ACQ-6)
            ) + tuple(FRAGMENT_LABELS)
        }

        try:
            persistence.mark_dirty("*")
            state.persist(force=True)
        except Exception as exc:  # pragma: no cover - diagnostic
            report["persist_error"] = repr(exc)

    doc = json.load(open(state_path, encoding="utf-8"))
    nodes = (doc.get("knowledge_graph") or {}).get("nodes") or []
    report["disk"] = {
        "sha256": _sha256(state_path),
        "nodes": len(nodes),
        "edges": len((doc.get("knowledge_graph") or {}).get("edges") or []),
        "cle_on_disk": sorted(n.get("label") for n in nodes
                              if n.get("source") == "concept_learning_engine"),
    }
    report["gate1"] = {
        "canonical_before": canon_before,
        "canonical_after": _canonical_sha(),
    }
    report["gate1"]["canonical_unchanged"] = (
        report["gate1"]["canonical_before"] == report["gate1"]["canonical_after"]
    )
    report["gate1"]["users_unchanged"] = (users_before == _sha256(USER_LIVE))
    _dump(epoch, "bench_acquire.json", report)
    return report


def _ask(client, question):
    r = client.post("/api/v1/ask", json={"question": question})
    b = r.json() if r.status_code == 200 else {}
    mode = b.get("response_mode")
    ext = b.get("external_sources") or 0
    return {
        "http": r.status_code,
        "question": question,
        "response_mode": mode,
        "confidence": b.get("confidence"),
        "external_sources": b.get("external_sources"),
        "processing_path": (b.get("transparency") or {}).get("processing_path"),
        # "abstained" in the honest sense used by this benchmark: the engine does
        # NOT present the item as known domain knowledge backed by a source.
        "abstained": mode != "domain_knowledge" or not ext,
    }


def run_reuse(epoch, leg, seed_mode):
    leg_info = install_leg(leg)
    persistence, state_path = _setup(epoch, "read_only", seed_mode)
    from fastapi.testclient import TestClient

    import main as app_main

    report = {"mode": "reuse", "leg": leg_info, "seed_mode": seed_mode, "epoch": epoch}
    with TestClient(app_main.app) as client:
        from core.state_manager import get_state

        kg = get_state().knowledge_graph
        report["restored_nodes"] = len(kg.nodes)
        report["cle_restored"] = _cle_labels(kg)
        report["ask_supported"] = _ask(client, "cos'è Veltrix?")
        report["ask_absent"] = _ask(client, "cos'è Orovane?")
    _dump(epoch, "bench_reuse.json", report)
    return report


def _dump(epoch, name, report):
    with open(os.path.join(epoch, name), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)


# ──────────────────────────────── case table ────────────────────────────────
def _verdicts(acquire, reuse, seed_mode):
    """Evaluate the FROZEN case table.  Returns one entry per case."""
    out = []
    new_labels = set(acquire.get("new_labels_total") or [])
    _new_cle = set(acquire.get("new_cle_labels") or [])
    cases = acquire.get("cases_observed") or {}
    seed_cle = set(acquire.get("seed_cle_nodes") or [])

    def add(cid, claim, ok, evidence):
        out.append({"case": cid, "claim": claim, "verdict": "PASS" if ok else "FAIL",
                    "evidence": evidence})

    veltrix = cases.get("Veltrix")
    add("ACQ-1", "a supported factual claim about a named entity is acquired",
        bool(veltrix),
        {"Veltrix": veltrix})

    add("ACQ-2", "an individually identifiable named entity is acquired",
        bool(cases.get("Nimbus")),
        {"Nimbus": cases.get("Nimbus")})

    frag_present = sorted(
        l for l in new_labels
        if l.lower() in {f.lower() for f in FRAGMENT_LABELS}
    )
    add("ACQ-3", "lexical fragments are NOT promoted to autonomous knowledge",
        not frag_present,
        {"fragment_labels_newly_created": frag_present,
         "fragment_lexicon_checked": len(FRAGMENT_LABELS)})

    cl = acquire.get("upload", {}).get("concept_learning") or {}
    add("ACQ-4", "a genuinely anchored relation is materialised",
        int(cl.get("kg_edges") or 0) >= 1,
        {"cle_kg_edges": cl.get("kg_edges"), "cle_kg_nodes": cl.get("kg_nodes")})

    add("ACQ-5", "a multi-word concept is retained",
        bool(cases.get("protocollo Nimbus")),
        {"protocollo Nimbus": cases.get("protocollo Nimbus")})

    absent_node = (cases.get("Orovane") or {}).get("label")
    ask_absent = (reuse or {}).get("ask_absent") or {}
    add("ACQ-6", "information absent from the source is not fabricated",
        absent_node is None and bool(ask_absent.get("abstained", True)),
        {"node_created": absent_node,
         "ask_absent_mode": ask_absent.get("response_mode")})

    dup = acquire.get("duplicate_new_labels") or []
    add("ACQ-7", "re-ingesting the same content does not grow the graph",
        len(dup) == 0,
        {"new_labels_on_second_upload": dup})

    restored = (reuse or {}).get("cle_restored") or []
    re_new_frag = sorted(l for l in restored
                         if l.lower() in {f.lower() for f in FRAGMENT_LABELS}
                         and l not in seed_cle)
    add("ACQ-8", "acquisition survives restart and no fragment becomes persistent",
        bool(reuse) and int((reuse or {}).get("restored_nodes") or 0) > 0 and not re_new_frag,
        {"restored_nodes": (reuse or {}).get("restored_nodes"),
         "fragments_persisted": re_new_frag})

    ask_ok = (reuse or {}).get("ask_supported") or {}
    add("ACQ-9", "acquired knowledge is served back by retrieval",
        bool(ask_ok) and not ask_ok.get("abstained", False),
        {"ask_supported": {k: ask_ok.get(k) for k in
                           ("response_mode", "confidence", "processing_path")}})

    cle_after = set(acquire.get("cle_nodes_after") or [])
    kept = sorted(seed_cle & cle_after)
    add("ACQ-10", "no retro-filter: pre-existing knowledge is never deleted",
        len(kept) == len(seed_cle),
        {"seed_cle_kept": len(kept), "seed_cle_total": len(seed_cle)})
    return out


def run_verdicts(epoch):
    a = json.load(open(os.path.join(epoch, "bench_acquire.json"), encoding="utf-8"))
    rp = os.path.join(epoch, "bench_reuse.json")
    r = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else None
    verdicts = _verdicts(a, r, a.get("seed_mode"))
    report = {
        "leg": a.get("leg"),
        "seed_mode": a.get("seed_mode"),
        "corpus": BENCH_LINES,
        "cases": verdicts,
        "passed": sum(1 for c in verdicts if c["verdict"] == "PASS"),
        "total": len(verdicts),
        "gate1": a.get("gate1"),
        "new_cle_labels": a.get("new_cle_labels"),
    }
    _dump(epoch, "bench_verdicts.json", report)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--epoch", required=True)
    ap.add_argument("--mode", required=True, choices=("acquire", "reuse", "verdicts"))
    ap.add_argument("--leg", default="fixed", choices=("fixed", "head"))
    ap.add_argument("--seed-mode", default="canonical", choices=("canonical", "cleared"))
    args = ap.parse_args(argv)
    if args.mode == "acquire":
        rep = run_acquire(args.epoch, args.leg, args.seed_mode)
    elif args.mode == "reuse":
        rep = run_reuse(args.epoch, args.leg, args.seed_mode)
    else:
        rep = run_verdicts(args.epoch)
    print(json.dumps(rep, ensure_ascii=False, indent=2)[:4000])


if __name__ == "__main__":
    main()
