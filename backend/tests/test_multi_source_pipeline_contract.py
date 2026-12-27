"""Multi-source acquisition pipeline — versioned regression (real runtime).

The claim under test is the one AEON is defined by:

    it acquires from MORE THAN ONE source, and every source goes through the
    SAME pipeline: extraction -> candidate -> validation -> consolidation ->
    Knowledge Graph -> answer; it is NOT an LLM (no generative model is invoked
    on the exercised path), yet it answers natural questions from what it
    consolidated.

Pre-registered gates (no threshold touched, no KG writer added):

  P1  three distinct source classes (``file``, ``document``, ``web``) each
      produce at least one VALIDATED candidate and zero rejected/conflicting
      on their own real content;
  P2  the Knowledge Graph grows for every source (nodes_delta >= 1,
      knowledge_delta >= 1) — acquisition is not a dry-run report;
  P3  the concept is ONE node, ``verified``, and carries provenance from ALL
      THREE source classes (multi-source evidence on the same entity);
  P4  every consolidated edge carries the KAE marker ``validated:<candidate>``
      — the edge is traceable to the candidate that produced it;
  P5  ``/ask`` answers from the Knowledge Graph for every natural spelling of
      the same question (accented, ASCII ``e'``, bare ``e``, identity form),
      with ``processing_path == knowledge_graph`` and external sources present;
  P6  non-LLM: zero generative modules loaded at runtime on the exercised path
      and zero static generative imports on the exercised modules;
  P7  GATE1: ``backend/state.json`` and ``backend/data/users.json`` are
      byte-identical before/after the whole test.

Isolation: reuses the per-module epoch allocated by ``conftest`` (SAVE_PATH and
``_ASSET_DIR`` already redirected), seeds that epoch with a COPY of the live
canonical and boots ``main`` restored over it. Nothing here writes the live
canonical or the live auth store.

Run (from backend/):
    .venv/bin/python -m pytest tests/test_multi_source_pipeline_contract.py -v -p no:randomly
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys

import pytest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

CONCEPT = "Zephyrion"

# Three classes, three different real contents. Each sentence was chosen after
# probing the canonical extractor: they yield is_a / supports / written_in
# relations that the validator accepts (conf 0.65 >= 0.55).
SOURCES = [
    ("file", "zephyrion_field_manual.md", [
        "Zephyrion è un linguaggio di programmazione.",
        "Zephyrion supporta la programmazione orientata agli oggetti.",
    ]),
    ("document", "zephyrion_internal_spec.txt", [
        "Zephyrion è basato su LLVM.",
    ]),
    ("web", "https://example.org/zephyrion/compiler", [
        "Il compilatore di Zephyrion è scritto in Rust.",
    ]),
]

# The SAME question in its natural spellings. All must reach the KG: before the
# ASCII-accent fix only the first one did (the others degraded to
# hypothesis / file+memory with domain=None).
NATURAL_QUERIES = [
    "cos'è Zephyrion?",      # accented (baseline)
    "cos'e' Zephyrion?",     # "è" rendered as "e'"
    "cos e Zephyrion?",      # apostrophe omitted
    "cosa e Zephyrion?",     # analytic with a bare "e"
    "chi è Zephyrion?",      # identity interrogative
]

# Generative inference entry points. Deliberately EXCLUDED: transformers /
# huggingface_hub — host libraries of the deterministic 384-dim encoder, never
# a generative model by themselves.
GENERATIVE = [
    "AutoModelForCausalLM", "AutoModelForSeq2SeqLM",
    "openai", "anthropic", "llama_cpp", "langchain",
    "ollama", "groq", "cohere", "google.generative", "mistralai",
    "diffusers",
]

# Modules actually exercised by acquisition + answer.
EXERCISED = [
    "core/knowledge_extraction.py",
    "core/knowledge_acquisition_engine.py",
    "core/candidate_knowledge.py",
    "core/validation_pipeline.py",
    "core/source_continuum.py",
    "core/cognitive_router.py",
    "core/knowledge_query_service.py",
    "core/synthesis_orchestrator.py",
    "core/answer",
    "api/routes/ask.py",
    "api/routes/source_continuum.py",
]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _loaded_generative():
    return sorted(
        m for m in sys.modules
        if any(m == g or m.startswith(g + ".") for g in GENERATIVE)
    )


def _static_generative_hits():
    hits = {}
    for rel in EXERCISED:
        p = os.path.join(BACKEND, rel)
        files = (sorted(os.path.join(p, f) for f in os.listdir(p) if f.endswith(".py"))
                 if os.path.isdir(p) else ([p] if os.path.exists(p) else []))
        for f in files:
            try:
                txt = open(f, encoding="utf-8").read()
            except OSError:
                continue
            for g in GENERATIVE:
                if re.search(rf"^\s*(import|from)\s+{re.escape(g)}\b", txt, re.M):
                    hits.setdefault(g, []).append(os.path.relpath(f, BACKEND))
    return hits


def _source_class(token: str) -> str:
    """`file:x` -> file, `document:x` -> document, `web:https://…` -> web."""
    return str(token).split(":", 1)[0].strip().lower()


# --------------------------------------------------------------------------
# fixture: run the whole pipeline ONCE in the isolated module epoch
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def pipeline():
    import core.persistence as persistence

    run_state = persistence.SAVE_PATH
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    shutil.copyfile(CANONICAL_LIVE, run_state)

    canonical_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    from fastapi.testclient import TestClient  # noqa: E402

    import main as m  # noqa: E402  (after epoch seeding, like the certified probes)
    from api.routes._shared import _sm  # noqa: E402
    from core.state_manager import get_state  # noqa: E402

    out = {"sources": [], "queries": {}, "canonical_before": canonical_before}

    with TestClient(m.app) as client:
        kg = _sm.knowledge_graph
        # sanity: the epoch is a genuinely RESTORED canonical copy
        assert len(kg.nodes) >= 100, "restore did not load the canonical KG"
        assert kg.find_node(CONCEPT) is None, "concept must be absent at start"

        kqs = get_state().cognitive_router._knowledge_query_service
        out["baseline_aggregate"] = kqs.aggregate()
        out["baseline_kg"] = {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        for source_type, origin, units in SOURCES:
            reg = client.post(
                "/api/v1/source-continuum/register",
                json={"origin": origin, "source_type": source_type,
                      "units": units},
            )
            assert reg.status_code == 200, reg.text[:300]
            sid = reg.json()["source_id"]

            proc = client.post(
                f"/api/v1/source-continuum/sources/{sid}/process",
                json={"max_units": len(units), "reason": "initial_acquisition"},
            )
            assert proc.status_code == 200, proc.text[:300]
            out["sources"].append({
                "source_type": source_type,
                "origin": origin,
                "report": proc.json(),
            })

        # Snapshot right after the declared sources: the source-continuum share
        # of the validated delta must be exactly what those sources reported.
        out["after_sources_aggregate"] = kqs.aggregate()
        out["after_sources_kg"] = {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        # ── entry point 2: direct learn (KAE CandidateStore) ────────────────
        learn = client.post("/api/v1/knowledge/learn", json={
            "text": "Nimbus è un framework di orchestrazione distribuita. "
                    "Nimbus supporta l'isolamento dei processi.",
            "source": "direct_learn_probe",
        })
        assert learn.status_code == 200, learn.text[:300]
        out["learn"] = learn.json()

        # ── entry point 3: multipart upload (file_parser → semantic channel) ─
        upload = client.post(
            "/api/v1/files/upload?save_to_disk=false",
            files={"file": ("orbital_notes.txt",
                            "Orbital è una piattaforma di telemetria. "
                            "Orbital supporta la replicazione dei dati.".encode(),
                            "text/plain")},
        )
        assert upload.status_code == 200, upload.text[:300]
        out["upload"] = upload.json()

        out["aggregate"] = kqs.aggregate()
        out["kg"] = {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        node = kg.find_node(CONCEPT)
        out["node"] = None if node is None else {
            "verified": bool(getattr(node, "verified", False)),
            "sources": list(getattr(node, "sources", []) or []),
            "labels": [str(getattr(node, "label", ""))],
        }

        edges = []
        if node is not None:
            for e in kg.edges or []:
                if node.id not in (
                    getattr(e, "source_id", None), getattr(e, "target_id", None)
                ):
                    continue
                other_id = (
                    e.target_id if e.source_id == node.id else e.source_id
                )
                other = kg.nodes.get(other_id)
                edges.append({
                    "relation_type": getattr(e, "relation_type", ""),
                    "other_label": getattr(other, "label", "") if other else "",
                    "rules": list(getattr(e, "rules", []) or []),
                })
        out["edges"] = edges

        # ── a bare concept name must reach the KG like "cos'è X?" does ──────
        bare = client.post("/api/v1/ask", json={"question": "Zephyrion"})
        bare_body = bare.json() if bare.status_code == 200 else {}
        bare_tr = bare_body.get("transparency") or {}
        out["bare_query"] = {
            "http": bare.status_code,
            "mode": bare_body.get("response_mode"),
            "processing_path": bare_tr.get("processing_path"),
            "external_sources": bare_body.get("external_sources"),
            "answer": (bare_body.get("answer") or "")[:400],
        }

        # ── the two other entry points must land in the same KG and answer ──
        out["entry_nodes"] = {}
        out["entry_queries"] = {}
        for concept in ("Nimbus", "Orbital"):
            n = kg.find_node(concept)
            out["entry_nodes"][concept] = None if n is None else {
                "verified": bool(getattr(n, "verified", False)),
                "sources": list(getattr(n, "sources", []) or []),
            }
            q = f"cos'è {concept}?"
            rq = client.post("/api/v1/ask", json={"question": q})
            body = rq.json() if rq.status_code == 200 else {}
            tr = body.get("transparency") or {}
            out["entry_queries"][concept] = {
                "http": rq.status_code,
                "mode": body.get("response_mode"),
                "processing_path": tr.get("processing_path"),
                "external_sources": body.get("external_sources"),
                "answer": (body.get("answer") or "")[:400],
            }

        for q in NATURAL_QUERIES:
            r = client.post("/api/v1/ask", json={"question": q})
            body = r.json() if r.status_code == 200 else {}
            tr = body.get("transparency") or {}
            out["queries"][q] = {
                "http": r.status_code,
                "mode": body.get("response_mode"),
                "processing_path": tr.get("processing_path"),
                "external_sources": body.get("external_sources"),
                "answer": (body.get("answer") or "")[:400],
            }

    out["canonical_after"] = _sha256(CANONICAL_LIVE)
    out["users_after"] = _sha256(USER_LIVE)
    out["users_before"] = users_before
    out["loaded_generative"] = _loaded_generative()
    out["static_generative"] = _static_generative_hits()
    return out


# --------------------------------------------------------------------------
# P1 — every source class runs the pipeline and validates its own content
# --------------------------------------------------------------------------
def test_P1_every_source_class_produces_validated_candidates(pipeline):
    reports = pipeline["sources"]
    assert [s["source_type"] for s in reports] == ["file", "document", "web"]

    for s in reports:
        r = s["report"]
        label = f"{s['source_type']}:{s['origin']}"
        assert r["validated"] >= 1, f"{label} validated nothing: {r}"
        assert r["rejected"] == 0, f"{label} rejected real content: {r}"
        assert r["conflicting"] == 0, f"{label} saw a fake conflict: {r}"


def test_P1_candidate_store_grew_by_the_validated_amount(pipeline):
    before = pipeline["baseline_aggregate"]
    after = pipeline["after_sources_aggregate"]
    validated_delta = after["validated"] - before["validated"]
    expected = sum(s["report"]["validated"] for s in pipeline["sources"])
    assert expected >= 4
    assert validated_delta == expected, (
        "every VALIDATED candidate must be visible to the CandidateStore "
        f"(store +{validated_delta}, pipeline {expected})"
    )
    # The whole population must stay a partition: no candidate lost.
    assert (after["validated"] + after["pending"] + after["rejected"]
            + after["conflicting"]) == after["candidate"]


# --------------------------------------------------------------------------
# P2 — the KG actually grows for every source
# --------------------------------------------------------------------------
def test_P2_kg_grows_for_every_source(pipeline):
    base = pipeline["baseline_kg"]
    now = pipeline["kg"]
    assert now["nodes"] > base["nodes"]
    assert now["edges"] > base["edges"]

    for s in pipeline["sources"]:
        r = s["report"]
        assert r["nodes_delta"] >= 1, f"{s['source_type']} did not add a node: {r}"
        assert r["knowledge_delta"] >= 1, (
            f"{s['source_type']} added no consolidated knowledge: {r}")


# --------------------------------------------------------------------------
# P3 — one concept, verified, with evidence from ALL THREE source classes
# --------------------------------------------------------------------------
def test_P3_concept_is_one_verified_node_with_multi_source_provenance(pipeline):
    node = pipeline["node"]
    assert node is not None, f"{CONCEPT} was never created"
    assert node["labels"] == [CONCEPT]
    assert node["verified"] is True

    classes = {_source_class(t) for t in node["sources"]}
    assert {"file", "document", "web"} <= classes, (
        f"provenance classes missing: {sorted(classes)} from {node['sources']}"
    )


# --------------------------------------------------------------------------
# P4 — every consolidated edge is traceable to the candidate that produced it
# --------------------------------------------------------------------------
def test_P4_consolidated_edges_are_traceable_to_candidates(pipeline):
    edges = pipeline["edges"]
    assert len(edges) >= 4, f"expected >=4 relations, got {edges}"

    for e in edges:
        assert any(str(r).startswith("validated:")
                   for r in e["rules"]), (
            f"edge {CONCEPT} -> {e['other_label']} has no KAE marker: {e['rules']}"
        )

    predicates = {e["relation_type"] for e in edges}
    assert {"is_a", "supports"}.issubset(predicates) or (
        any("is_a" in p for p in predicates)
        and any("support" in p for p in predicates)
    ), f"relation taxonomy not honoured: {predicates}"


# --------------------------------------------------------------------------
# P5 — /ask answers from the KG for every natural spelling
# --------------------------------------------------------------------------
def test_P5_every_natural_query_answers_from_the_knowledge_graph(pipeline):
    for q, r in pipeline["queries"].items():
        assert r["http"] == 200, f"{q!r} -> HTTP {r['http']}"
        assert r["mode"] == "domain_knowledge", (
            f"{q!r} degraded to {r['mode']!r} (path={r['processing_path']})")
        assert r["processing_path"] == "knowledge_graph", (
            f"{q!r} was not attributed to the graph (path={r['processing_path']})")
        assert (r["external_sources"] or 0) >= 1, (
            f"{q!r} reported no external source")
        assert CONCEPT.lower() in (r["answer"] or "").lower(), (
            f"{q!r} answered without the concept: {r['answer'][:160]}")


def test_P5_answer_is_composed_from_the_consolidated_relations(pipeline):
    """The answer must reflect what was consolidated, not a generic template."""
    answer = pipeline["queries"]["cos'è Zephyrion?"]["answer"].lower()
    assert "linguaggio di programmazione" in answer
    assert "programmazione orientata agli oggetti" in answer


# --------------------------------------------------------------------------
# P6 — it is NOT an LLM
# --------------------------------------------------------------------------
def test_P6_no_generative_model_on_the_exercised_path(pipeline):
    assert pipeline["loaded_generative"] == [], (
        f"generative modules loaded: {pipeline['loaded_generative']}")
    assert pipeline["static_generative"] == {}, (
        f"static generative imports: {pipeline['static_generative']}")


# --------------------------------------------------------------------------
# P7 — GATE1
# --------------------------------------------------------------------------
@pytest.mark.live_canonical
def test_P7_canonical_and_users_byte_identical(pipeline):
    assert pipeline["canonical_after"] == pipeline["canonical_before"]
    assert pipeline["users_after"] == pipeline["users_before"]


# --------------------------------------------------------------------------
# P8 — the other two real entry points feed the SAME pipeline
# --------------------------------------------------------------------------
def test_P8_direct_learn_uses_the_kae_pipeline(pipeline):
    body = pipeline["learn"]
    assert body.get("success") is True
    assert body.get("candidates_submitted", 0) >= 1
    assert body.get("candidates_validated", 0) >= 1
    assert body.get("candidates_validated", 0) <= body.get("candidates_submitted", 0)


def test_P8_file_upload_uses_the_semantic_channel(pipeline):
    body = pipeline["upload"]
    assert body.get("status") == "ok"
    semantic = body.get("semantic") or {}
    assert semantic.get("success") is True
    assert semantic.get("candidates_validated", 0) >= 1


def test_P8_entry_point_concepts_answer_from_the_kg(pipeline):
    nodes = pipeline["entry_nodes"]
    for concept in ("Nimbus", "Orbital"):
        node = nodes[concept]
        assert node is not None, f"{concept} was never created"
        assert node["verified"] is True, f"{concept} is not verified"
        assert any(str(s).startswith("file:") for s in node["sources"]), (
            f"{concept} has no documentary provenance: {node['sources']}")

    for concept, r in pipeline["entry_queries"].items():
        assert r["http"] == 200, f"{concept}: HTTP {r['http']}"
        assert r["mode"] == "domain_knowledge", f"{concept}: {r}"
        assert r["processing_path"] == "knowledge_graph", f"{concept}: {r}"
        assert (r["external_sources"] or 0) >= 1, f"{concept}: {r}"
        assert concept.lower() in (r["answer"] or "").lower(), (
            f"{concept} answered without the concept: {r['answer'][:160]}")


def test_P8_final_population_is_still_a_partition(pipeline):
    after = pipeline["aggregate"]
    assert (after["validated"] + after["pending"] + after["rejected"]
            + after["conflicting"]) == after["candidate"]
    assert (after["signal"] + after["acquired"]
            + after["consolidated"]) == pipeline["kg"]["nodes"]


def test_P9_bare_concept_name_answers_from_the_kg(pipeline):
    """A bare noun phrase is a natural way to ask: it must not fall back to
    the generic memory path when the concept is in the graph."""
    r = pipeline["bare_query"]
    assert r["http"] == 200, r
    assert r["mode"] == "domain_knowledge", r
    assert r["processing_path"] == "knowledge_graph", r
    assert (r["external_sources"] or 0) >= 1, r
    assert "zephyrion" in (r["answer"] or "").lower(), r
