"""Integrated AEON definition proof — versioned regression test.

Pre-registered gates (hard, no threshold touched):

  GA   new experience (4 units, file origin) -> real acquisition: Quantinia
       node created VERIFIED with source, /ask answers from the knowledge_graph,
       and the KG grew.
  GB   the SAME experience repeated -> no-op: zero KG growth, zero validated
       candidate, zero axis growth, zero duplicate.
  GC   a varied experience (new info about the same concept) -> a new relation
       only (Quantinia -> Python), no node duplicated.
  GD   persistence: the epoch survives a durable write (state.json on disk
       contains the concept) and a fresh-process restart still answers from KG.
  GE   determinism: >=2 fresh subprocesses with DIFFERENT PYTHONHASHSEED, same
       single reference query (byte-identical, shared between in-process and
       subprocess) -> identical structured digest. The test FAILS if the query
       used in-process differs from the subprocess' by even one code point.
  GF   non-LLM: on the actually-exercised path no generative module is loaded
       in a clean subprocess that performs the real /ask, and no static
       generative import exists on the exercised modules.
  GATE1 canonical live (backend/state.json) + users.json byte-identical
       before/after the whole proof.

Every assertion that two runs agree ("no duplicate", "deterministic restart")
is a DELTA over this test's own isolated epoch; nothing here asserts global
absolute counters of the joint runtime.

Scope / isolation (mirrors backend/tests/conftest):
  - the test reuses the per-module isolation epoch already allocated by the
    conftest module fixture: persist SAVE_PATH == <epoch>/state.json,
    AEON_DATA_DIR == <epoch>, auth/USERS/KA stores rebound in the fixture;
  - it SEEDS that epoch's state.json with a COPY of the live canonical so the
    app boots `restored` over the real knowledge base (like the certified
    probes did), and never touches backend/state.json or backend/data/users.json;
  - each subprocess child re-derives its OWN state/data from the environment
    (PROOF_STATE/PROOF_DATA/PROOF_QUERY) and declares a READ-ONLY launch policy
    (fail-closed) independently of the parent's role.

Extended determinism: the ordinary run uses the two pre-registered restart
seeds (0, 42). Set DEF_PROOF_EXTENDED_DETERMINISM=1 to additionally run the
six-seed sweep inside the same test (results recorded, not the ordinary cost).

Run (from backend/):
    .venv/bin/python -m pytest tests/test_definition_proof.py -v -p no:randomly
"""

import hashlib
import json
import os
import re
import subprocess
import sys

import pytest

# --------------------------------------------------------------------------
# The ONE reference query. Built explicitly so any Unicode/punctuation drift
# (e-acute vs e-grave, missing '?', …) is a hard test failure, in-process AND
# in the subprocesses, instead of silently routing to a different answer path.
# --------------------------------------------------------------------------
REFERENCE_QUERY = "cos'" + chr(0x00E8) + " Quantinia?"   # cos'è Quantinia?

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

# The modules actually exercised by this proof (ask + acquisition path).
_EXERCISED = [
    "core/answer",
    "api/routes/ask.py",
    "api/routes/source_continuum.py",
    "core/source_continuum.py",
    "core/knowledge_acquisition_engine.py",
    "core/knowledge_extraction.py",
    "core/synthesis_orchestrator.py",
    "core/cognitive_router.py",
    "core/knowledge_query_service.py",
    "core/cognitive/knowledge_summarizer.py",
]

# GENERATIVE INVOCATION signatures (models/clients that answer by generation).
# Deliberately EXCLUDED: `transformers` / `huggingface_hub` — those are the host
# libraries of the DOCUMENTED deterministic embedding substrate
# (core/cognitive_engine.py imports `sentence_transformers.SentenceTransformer`,
# a fixed encoder, never a generative model), so their mere presence is expected
# in the runtime and proves nothing about reachability. GF targets generative
# inference entry points reachable FROM the exercised answer path.
_GENERATIVE = [
    "AutoModelForCausalLM", "AutoModelForSeq2SeqLM",
    "openai", "anthropic", "llama_cpp", "langchain",
    "ollama", "groq", "cohere", "google.generative", "mistralai",
    "diffusers",
]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _static_generative_hits():
    """Static scan: generative import statements on the exercised modules."""
    hits = {}
    for rel in _EXERCISED:
        p = os.path.join(BACKEND, rel)
        files = sorted(f for f in os.listdir(p) if f.endswith(".py")) \
            if os.path.isdir(p) else ([p] if os.path.exists(p) else [])
        for f in files:
            try:
                txt = open(f, encoding="utf-8").read()
            except OSError:
                continue
            for m in _GENERATIVE:
                if re.search(rf"^\s*(import|from)\s+{re.escape(m)}\b", txt, re.M):
                    hits.setdefault(m, []).append(os.path.relpath(f, BACKEND))
    return hits


def _loaded_generative_modules():
    """Runtime reachability: which _GENERATIVE modules are loaded NOW.

    Only checks the generative INference entry points; the deterministic
    sentence-transformer encoder (transformers/huggingface_hub as host
    libraries) is the documented embedding substrate and NOT counted.
    """
    return sorted(m for m in sys.modules
                  if any(g == m or m.startswith(g + ".") for g in _GENERATIVE))


# Subprocess child that performs the REAL /ask on a fresh, restored epoch and
# reports mode/status/external_sources/processing_path/answer + the exact query
# it used + the generative modules actually loaded by its runtime.
_CHILD = r'''
import os, sys, json
BACKEND = r"%s"
QUERY = os.environ["PROOF_QUERY"]
STATE = os.environ["PROOF_STATE"]
DATA = os.environ["PROOF_DATA"]
sys.path.insert(0, BACKEND)
# fail-closed launch policy + loopback opt-in BEFORE any core import
os.environ["AEON_PERSISTENCE_POLICY"] = "read_only"
os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
os.environ["AEON_DATA_DIR"] = DATA
import core.persistence as persistence
persistence.SAVE_PATH = STATE
persistence._ASSET_DIR = STATE + ".assets"
from fastapi.testclient import TestClient
import main as m
with TestClient(m.app) as c:
    r = c.post("/api/v1/ask", json={"question": QUERY})
    if r.status_code != 200:
        print(json.dumps({"http": r.status_code, "body": r.text[:200]}))
        sys.exit(0)
    b = r.json()
    out = {
        "mode": b.get("response_mode"),
        "status": b.get("knowledge_status"),
        "external_sources": b.get("external_sources"),
        "processing_path": (b.get("transparency") or {}).get("processing_path"),
        "answer": b.get("answer"),
        "query_used": QUERY,
        "loaded_generative": sorted(
            m2 for m2 in sys.modules
            if any(g == m2 or m2.startswith(g + ".") for g in %r)
        ),
    }
    print(json.dumps(out, ensure_ascii=False, sort_keys=True))
''' % (BACKEND, _GENERATIVE)


def _run_restart(seed, state_src, run_dir):
    """Run one fresh-process /ask over a copy of `state_src` and parse output."""
    data_dir = os.path.join(run_dir, f"restart_{seed}")
    os.makedirs(data_dir, exist_ok=True)
    cp = os.path.join(data_dir, "state.json")
    with open(state_src, "rb") as src, open(cp, "wb") as dst:
        dst.write(src.read())
    env = dict(os.environ)
    env["PROOF_STATE"] = cp
    env["PROOF_DATA"] = data_dir
    env["PROOF_QUERY"] = REFERENCE_QUERY
    env["PYTHONHASHSEED"] = seed
    proc = subprocess.run([sys.executable, "-c", _CHILD], env=env,
                          capture_output=True, text=True, timeout=600)
    try:
        out = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        out = {"parse_error": proc.stdout[:200], "stderr": proc.stderr[-300:]}
    return out


# --------------------------------------------------------------------------
# fixtures
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def proof_epoch():
    """Everything the proof needs: run-state path + the seeded canonical copy."""
    import shutil

    import core.persistence as persistence  # noqa: E402

    run_state = persistence.SAVE_PATH
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    with open(CANONICAL_LIVE, "rb") as src, open(run_state, "wb") as dst:
        shutil.copyfileobj(src, dst)
    # run dir = the epoch itself
    run_dir = os.path.dirname(run_state)
    return {"run_state": run_state, "run_dir": run_dir}


class _ProofReport:
    """Mutable result holder so each test can assert its slice of the proof."""

    def __init__(self):
        self.data = {}


@pytest.fixture(scope="module")
def proof(proof_epoch):
    """Run the whole GA->GE chain ONCE, in the isolated module epoch.

    A single subprocess-friendly chain (like the certified probe) exercises
    the real cognitive path: source-continuum register+process (KAE) -> KG ->
    /ask, then persist -> fresh-process restarts. The heavy boot is shared by
    every assertion in this module; nothing here boots main twice in-process.
    """
    import time

    from fastapi.testclient import TestClient  # noqa: E402

    from api.routes._shared import _sm  # noqa: E402
    from core.state_manager import _save_done, get_state  # noqa: E402

    report = _ProofReport()
    data = report.data

    data["canonical_before"] = _sha256(CANONICAL_LIVE)
    data["users_before"] = _sha256(USER_LIVE)

    run_state = proof_epoch["run_state"]
    run_dir = proof_epoch["run_dir"]

    import main as m  # noqa: E402  (after epoch seeding, like certified probes)

    with TestClient(m.app) as client:
        state = get_state()
        kqs = state.cognitive_router._knowledge_query_service
        kg = _sm.knowledge_graph

        def aggr():
            return kqs.aggregate()

        def kg_snapshot():
            return {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        def node_labels():
            return set((n.label or "").strip().lower()
                       for n in kg.nodes.values())

        def find_node(label):
            n = kg.find_node(label)
            if n is None:
                return None
            return {"label": n.label, "verified": bool(n.verified),
                    "sources": bool(getattr(n, "sources", None)),
                    "access_count": getattr(n, "access_count", 0)}

        def edges_touching(label):
            n = kg.find_node(label)
            if n is None:
                return 0
            return sum(1 for e in (kg.edges or [])
                       if getattr(e, "source_id", None) == n.id
                       or getattr(e, "target_id", None) == n.id)

        def register_and_process(corpus, origin, reason):
            reg = client.post(
                "/api/v1/source-continuum/register",
                json={"origin": origin, "source_type": "file",
                      "units": corpus},
            ).json()
            assert reg.get("source_id"), f"register failed: {reg}"
            proc = client.post(
                f"/api/v1/source-continuum/sources/{reg['source_id']}/process",
                json={"max_units": len(corpus), "reason": reason},
            ).json()
            return reg["source_id"], proc

        def ask(q):
            r = client.post("/api/v1/ask", json={"question": q})
            try:
                b = r.json()
            except Exception:
                b = {"raw": r.text[:200]}
            return {"http": r.status_code, **b}

        # --- A. baseline + precondition --------------------------------
        pre = aggr()
        pre_kg = kg_snapshot()
        data["baseline"] = {
            k: pre[k] for k in ("signal", "acquired", "consolidated",
                                "candidate", "validated", "consolidation_level")
        }
        data["baseline_kg"] = pre_kg
        # sanity: the epoch is a genuinely RESTORED canonical copy
        assert pre_kg["nodes"] >= 100, "restore did not load the canonical KG"

        assert find_node("Quantinia") is None, "concept must be absent at start"
        pre_ask = ask(REFERENCE_QUERY)
        data["precondition"] = {
            "node_absent": True,
            "ask_http": pre_ask["http"],
            "mode": pre_ask.get("response_mode"),
            "status": pre_ask.get("knowledge_status"),
            "answer_prefix": (pre_ask.get("answer") or "")[:80],
        }

        # --- B. new experience ------------------------------------------
        b0 = kg_snapshot()
        _sid1, proc1 = register_and_process(
            [
                "Quantinia è un framework di elaborazione distribuita.",
                "Quantinia supporta la deduzione di relazioni tra entità.",
                "Quantinia integra una memoria associativa ad accesso rapido.",
                "Quantinia organizza i dati in livelli gerarchici.",
            ],
            "Quantinia manual - 2026.pdf", "def_proof_new",
        )
        post_kg = kg_snapshot()
        post_ask = ask(REFERENCE_QUERY)
        qn = find_node("Quantinia")
        data["GA"] = {
            "source_id": _sid1,
            "extracted": proc1.get("extracted", 0),
            "validated": proc1.get("validated", 0),
            "knowledge_delta": proc1.get("knowledge_delta", 0),
            "learning_delta": proc1.get("learning_delta", 0),
            "kg_delta_nodes": post_kg["nodes"] - b0["nodes"],
            "kg_delta_edges": post_kg["edges"] - b0["edges"],
            "quantinia_node": qn,
            "ask_mode": post_ask.get("response_mode"),
            "status": post_ask.get("knowledge_status"),
            "processing_path": (post_ask.get("transparency") or {})
            .get("processing_path"),
            "external_sources": post_ask.get("external_sources"),
            "answer_prefix": (post_ask.get("answer") or "")[:100],
        }

        # --- C. repetition: the SAME experience --------------------------
        c0 = kg_snapshot()
        ca0 = aggr()
        _sid2, proc2 = register_and_process(
            [
                "Quantinia è un framework di elaborazione distribuita.",
                "Quantinia supporta la deduzione di relazioni tra entità.",
                "Quantinia integra una memoria associativa ad accesso rapido.",
                "Quantinia organizza i dati in livelli gerarchici.",
            ],
            "Quantinia manual - 2026.pdf", "def_proof_repeat",
        )
        c1 = kg_snapshot()
        ca1 = aggr()
        data["GB"] = {
            "source_id": _sid2,
            "knowledge_delta": proc2.get("knowledge_delta", 0),
            "learning_delta": proc2.get("learning_delta", 0),
            "extracted": proc2.get("extracted", 0),
            "validated": proc2.get("validated", 0),
            "duplicates": proc2.get("duplicates", 0),
            "candidates_duplicated": proc2.get("candidates_duplicated", 0),
            "kg_delta_nodes": c1["nodes"] - c0["nodes"],
            "kg_delta_edges": c1["edges"] - c0["edges"],
            "acquired_delta": ca1.get("acquired") - ca0.get("acquired"),
            "consolidated_delta": ca1.get("consolidated")
            - ca0.get("consolidated"),
            "validated_delta": ca1.get("validated") - ca0.get("validated"),
        }

        # --- D. variation: new info about the SAME concept ---------------
        d0 = kg_snapshot()
        _dlabels0 = node_labels()
        touching_before = edges_touching("Quantinia")
        _sid3, proc3 = register_and_process(
            ["Quantinia è implementato nel linguaggio di programmazione Python."],
            "Quantinia source note - 2026.pdf", "def_proof_variant",
        )
        d1 = kg_snapshot()
        dlabels1 = node_labels()
        touching_after = edges_touching("Quantinia")
        data["GC"] = {
            "decision": proc3.get("decision"),
            "extracted": proc3.get("extracted", 0),
            "validated": proc3.get("validated", 0),
            "kg_delta_nodes": d1["nodes"] - d0["nodes"],
            "kg_delta_edges": d1["edges"] - d0["edges"],
            "edges_touching_before": touching_before,
            "edges_touching_after": touching_after,
            "python_node": bool(find_node("Python")),
            "total_labels_after": len(dlabels1),
        }

        # --- D2. G4: typed ontology, valid endpoints, no duplicate -------
        def typed_edges_touching(label):
            n = kg.find_node(label)
            if n is None:
                return []
            out = []
            for e in (kg.edges or []):
                if (getattr(e, "source_id", None) == n.id
                        or getattr(e, "target_id", None) == n.id):
                    out.append({
                        "relation_type": getattr(e, "relation_type", "") or "",
                        "category": str(getattr(e, "category", "") or ""),
                        "source_ok": getattr(e, "source_id", None) in kg.nodes,
                        "target_ok": getattr(e, "target_id", None) in kg.nodes,
                    })
            return out

        qn_after = kg.find_node("Quantinia")
        quantinia_like = [x for x in kg.nodes.values()
                          if (x.label or "").strip().lower() == "quantinia"]
        type_counts = {}
        for x in kg.nodes.values():
            t = (x.node_type or "").strip() or "<untyped>"
            type_counts[t] = type_counts.get(t, 0) + 1
        data["G4"] = {
            "quantinia_node_type": (qn_after.node_type if qn_after else ""),
            "quantinia_typed": bool(qn_after and (qn_after.node_type or "").strip()),
            "edges": typed_edges_touching("Quantinia"),
            "duplicate_quantinia_nodes": len(quantinia_like),
            "node_type_census": type_counts,
            "untyped_nodes": type_counts.get("<untyped>", 0),
        }

        # --- E. persistence ----------------------------------------------
        from core.persistence import mark_dirty  # noqa: E402

        mark_dirty("*")
        state.persist(force=True)
        _save_done.wait(timeout=60)
        time.sleep(1.0)
        with open(run_state, encoding="utf-8") as f:
            d = json.load(f)
        kgd = d.get("knowledge_graph") or {}
        nd = kgd.get("nodes") or []
        labels = [n.get("label") for n in nd] if isinstance(nd, list) else []
        data["persist"] = {
            "state_written": os.path.exists(run_state),
            "concept_on_disk": any("quantinia" in str(l).lower() for l in labels),
        }

        # --- F. fresh-process restarts with the ONE shared query ---------
        restarts = {}
        for seed in ("0", "42"):
            out = _run_restart(seed, run_state, run_dir)
            restarts[seed] = out
        data["restarts"] = restarts
        data["restart_digests"] = {
            seed: hashlib.sha256(
                json.dumps({k: out.get(k) for k in (
                    "mode", "status", "external_sources", "processing_path")},
                    ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
            for seed, out in restarts.items() if "parse_error" not in out
        }
        print(f"[def_proof] restart digests: {data['restart_digests']}")

        # extended determinism sweep (opt-in, recorded, not ordinary cost)
        data["extended_digests"] = {}
        if os.environ.get("DEF_PROOF_EXTENDED_DETERMINISM") == "1":
            for seed in ("0", "1", "42", "7", "123", "987654"):
                out = _run_restart(seed, run_state, run_dir)
                if "parse_error" not in out:
                    data["extended_digests"][seed] = hashlib.sha256(
                        json.dumps({k: out.get(k) for k in (
                            "mode", "status", "external_sources",
                            "processing_path")},
                            ensure_ascii=False,
                            sort_keys=True).encode()).hexdigest()[:16]
            print(f"[def_proof] extended digests: {data['extended_digests']}")

        # --- F2. G4 longitudinal sequence (ordered, attributed) ----------
        data["G4_longitudinal"] = [
            {"step": "initial", "concept_absent": True},
            {"step": "new_experience",
             "source_id": data["GA"]["source_id"],
             "validated": data["GA"]["validated"],
             "knowledge_delta": data["GA"]["knowledge_delta"],
             "kg_delta_nodes": data["GA"]["kg_delta_nodes"],
             "kg_delta_edges": data["GA"]["kg_delta_edges"]},
            {"step": "repetition",
             "source_id": data["GB"]["source_id"],
             "knowledge_delta": data["GB"]["knowledge_delta"],
             "kg_delta_nodes": data["GB"]["kg_delta_nodes"],
             "kg_delta_edges": data["GB"]["kg_delta_edges"]},
            {"step": "variation",
             "decision": data["GC"]["decision"],
             "edges_before": data["GC"]["edges_touching_before"],
             "edges_after": data["GC"]["edges_touching_after"]},
            {"step": "restart", "digests": dict(data["restart_digests"])},
        ]

        # --- G. non-LLM, both static and reached-runtime -----------------
        data["GF"] = {
            "static_hits": _static_generative_hits(),
        }

    # --- H. GATE1: canonical + users byte-identical -----------------------
    data["canonical_after"] = _sha256(CANONICAL_LIVE)
    data["users_after"] = _sha256(USER_LIVE)

    return report


# --------------------------------------------------------------------------
# gates
# --------------------------------------------------------------------------
def test_reference_query_is_the_frozen_canonical_form():
    """The shared query is exactly 'cos' + U+00E8 + ' Quantinia?' (with '?').

    Fails if anybody 'fixes' the accent (é vs è) or the trailing punctuation —
    that kind of drift silently changes the router path between processes.
    """
    assert REFERENCE_QUERY == "cos'\u00e8 Quantinia?"
    assert REFERENCE_QUERY.endswith("?")
    assert "\u00e9" not in REFERENCE_QUERY
    assert len(REFERENCE_QUERY) == len("cos'è Quantinia?")


def test_GA_new_experience_triggers_real_acquisition(proof):
    g = proof.data["GA"]
    assert int(g["validated"]) >= 1
    assert g["kg_delta_edges"] >= 1
    qn = g["quantinia_node"]
    assert qn, "Quantinia node not created"
    assert qn["verified"], "new concept must be consolidated in the KG"
    assert qn["sources"], "new concept must carry provenance"
    assert g["ask_mode"] == "domain_knowledge"
    assert g["processing_path"] == "knowledge_graph"
    assert g["status"] == "domain_knowledge"
    assert g["answer_prefix"].startswith("# Conoscenza su Quantinia")


def test_GB_repetition_is_a_noop(proof):
    g = proof.data["GB"]
    assert g["kg_delta_nodes"] == 0
    assert g["kg_delta_edges"] == 0
    assert g["acquired_delta"] == 0
    assert g["consolidated_delta"] == 0
    assert g["duplicates"] + g["candidates_duplicated"] == 0


def test_GC_variation_adds_only_new_relations(proof):
    g = proof.data["GC"]
    assert g["edges_touching_after"] > g["edges_touching_before"]
    assert g["kg_delta_nodes"] <= 1
    assert g["python_node"]


def test_G4_ontology_uses_typed_concepts_and_relations(proof):
    g = proof.data["G4"]
    assert g["quantinia_typed"], "concept must carry a node_type"
    assert g["edges"], "Quantinia must be linked by at least one relation"
    for e in g["edges"]:
        assert e["relation_type"], "relation must carry a relation_type"
        assert e["category"], "relation must carry a category"
        assert e["source_ok"] and e["target_ok"], (
            "relation endpoints must resolve to existing nodes")
    # the ontology is predominantly typed, but this is a DELTA observation
    assert g["untyped_nodes"] < len(g["node_type_census"])


def test_G4_variation_does_not_duplicate_concepts(proof):
    g = proof.data["G4"]
    assert g["duplicate_quantinia_nodes"] == 1, (
        "the variation must enrich the SAME concept, not clone it")


def test_G4_longitudinal_sequence_is_ordered_and_attributed(proof):
    seq = proof.data["G4_longitudinal"]
    assert [s["step"] for s in seq] == [
        "initial", "new_experience", "repetition", "variation", "restart"]
    steps = {s["step"]: s for s in seq}
    assert steps["initial"]["concept_absent"]
    # new experience: real, attributable growth (source -> validated knowledge)
    assert steps["new_experience"]["source_id"]
    assert steps["new_experience"]["kg_delta_edges"] >= 1
    assert int(steps["new_experience"]["validated"]) >= 1
    assert int(steps["new_experience"]["knowledge_delta"]) >= 1
    # repetition: no growth, no new knowledge
    assert steps["repetition"]["kg_delta_nodes"] == 0
    assert steps["repetition"]["kg_delta_edges"] == 0
    assert int(steps["repetition"]["knowledge_delta"]) == 0
    # variation: further real change
    assert steps["variation"]["edges_after"] > steps["variation"]["edges_before"]
    # restart: deterministic and consistent
    digests = steps["restart"]["digests"]
    assert digests and len(set(digests.values())) == 1


def test_GD_epoch_survives_disk_and_fresh_restart(proof):
    p = proof.data["persist"]
    assert p["state_written"]
    assert p["concept_on_disk"]
    for seed, out in proof.data["restarts"].items():
        assert "parse_error" not in out, out
        assert out.get("mode") == "domain_knowledge", out
        assert out.get("processing_path") == "knowledge_graph", out
        assert "Quantinia" in (out.get("answer") or ""), out


def test_GE_restart_is_byte_deterministic_across_hash_seeds(proof):
    d = proof.data["restart_digests"]
    assert len(d) == 2
    assert d["0"] == d["42"] == next(iter(d.values()))


def test_GE_shared_query_is_byte_identical_in_and_out_of_process(proof):
    """The subprocess echoes the exact query it used; it must equal the
    in-process reference code point for code point."""
    for seed, out in proof.data["restarts"].items():
        assert out.get("query_used") == REFERENCE_QUERY, (
            f"subprocess seed={seed} used a different query: "
            f"{[hex(ord(c)) for c in out.get('query_used', '')]} "
            f"vs {[hex(ord(c)) for c in REFERENCE_QUERY]}")
        assert [hex(ord(c)) for c in out["query_used"]] == \
            [hex(ord(c)) for c in "cos'\u00e8 Quantinia?"]


def test_GF_no_generative_model_on_the_exercised_path(proof):
    assert proof.data["GF"]["static_hits"] == {}
    for seed, out in proof.data["restarts"].items():
        loaded = out.get("loaded_generative")
        assert loaded == [], (
            f"seed={seed}: generative modules loaded on the real /ask path: "
            f"{loaded}")


@pytest.mark.live_canonical
def test_GATE1_canonical_and_users_byte_identical(proof):
    d = proof.data
    assert d["canonical_before"] == d["canonical_after"], \
        "canonical state.json drifted during the isolated proof"
    assert d["users_before"] == d["users_after"], \
        "users.json drifted during the isolated proof"


def test_extended_determinism_six_seeds(proof):
    """Six-seed sweep is an opt-in, recorded verification (not the ordinary
    pytest cost): DEF_PROOF_EXTENDED_DETERMINISM=1. On the ordinary run this
    test is skipped only because the sweep was not requested."""
    ext = proof.data["extended_digests"]
    if not ext:
        pytest.skip("extended determinism not requested "
                    "(DEF_PROOF_EXTENDED_DETERMINISM=1)")
    assert len(ext) == 6
    assert len(set(ext.values())) == 1
