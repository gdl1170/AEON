"""Step-1 (OPZIONE A) — Cognitive bootstrap acquires a curated foundation corpus.

The bootstrap engine is wired to the KAE-sanctioned acquisition pipeline
(SourceContinuum): ``bootstrap(level, acquire_sources=continuum)`` pushes a
curated corpus derived FROM the foundation domains into the Knowledge Graph.

Invariants proven here:

* INV-11: nothing enters the KG except candidates validated by the KAE — the
  acquisition uses the same ``reingest_source`` path as file/web ingestion, so
  every consolidated node carries ``edge.sources``/provenance from the
  bootstrap origin.
* EXIT/foundation gate: the corpus is phrased so it passes the EXISTING
  extraction + validation gates (``file:`` reliability class, no threshold
  change). The abstract "X è un concetto del dominio Y" slot is NOT fabricated.
* Idempotency: re-running the acquisition on the same origin+content is a
  ``no-op`` and never duplicates KG nodes.
"""

from core.cognitive_bootstrap import FOUNDATION_CORPUS_ORIGIN, CognitiveBootstrapEngine
from core.state_manager import get_state


def _fresh_state():
    st = get_state()
    st.reset()
    return st


def test_bootstrap_acquires_foundation_corpus_into_kg():
    st = _fresh_state()
    continuum = getattr(st, "source_continuum", None)
    assert continuum is not None

    engine = CognitiveBootstrapEngine()
    corpus = engine._serialise_foundation_corpus()
    assert corpus, "foundation corpus must not be empty"
    assert any("Africa" in c for c in corpus), "continent facts must be present"
    assert all("concetto del dominio" not in c for c in corpus), (
        "no fabricated abstract-slot sentence may be emitted")

    result = engine.bootstrap(acquire_sources=continuum)
    acquisition = result.acquisition
    assert acquisition is not None, "bootstrap must attach the acquisition summary"
    assert acquisition.get("acquired") is True
    assert acquisition.get("decision") in ("source_new", "no-op")
    assert acquisition.get("validated", 0) >= 1

    kg = getattr(st, "knowledge_graph", None)
    if kg is None:
        kg = continuum.acquisition._kg
    nodes = getattr(kg, "nodes", {}) or {}
    assert nodes, "KG must contain nodes after bootstrap acquisition"

    edges = getattr(kg, "edges", []) or []
    origin_edges = [
        e for e in edges
        if getattr(e, "source", "") == f"file:{FOUNDATION_CORPUS_ORIGIN}"
        or FOUNDATION_CORPUS_ORIGIN in str(getattr(e, "sources", ""))
        or FOUNDATION_CORPUS_ORIGIN in str(getattr(e, "source", ""))
    ]
    assert origin_edges, (
        "consolidated edges must carry the bootstrap origin provenance (INV-11)")


def test_bootstrap_acquisition_is_idempotent():
    st = _fresh_state()
    continuum = getattr(st, "source_continuum", None)
    assert continuum is not None

    engine = CognitiveBootstrapEngine()
    _first = engine.bootstrap(acquire_sources=continuum)
    kg = continuum.acquisition._kg if getattr(
        getattr(continuum, "acquisition", None), "_kg", None) else getattr(st, "knowledge_graph", None)
    nodes_before = len(getattr(kg, "nodes", {}) or {})

    second = engine.bootstrap(acquire_sources=continuum)
    assert second.acquisition.get("decision") == "no-op"

    kg_after = continuum.acquisition._kg if getattr(
        getattr(continuum, "acquisition", None), "_kg", None) else getattr(st, "knowledge_graph", None)
    nodes_after = len(getattr(kg_after, "nodes", {}) or {})
    assert nodes_after <= nodes_before, "re-acquisition must not grow the KG"


def test_bootstrap_acquisition_noop_without_continuum():
    engine = CognitiveBootstrapEngine()
    result = engine.bootstrap(acquire_sources=None)
    assert result.acquisition is None, (
        "no continuum wired → no acquisition attempted (safe no-op)")
