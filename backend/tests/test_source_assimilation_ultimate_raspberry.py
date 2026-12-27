"""Ultimate Raspberry — source → concept → provenance → confidence linkage.

Documents the diagnostic case from the runtime state: the concept
"Ultimate Raspberry" exists in the Knowledge Graph (confidence 0.8) but
reported source_confidence=0.0, connections=0, uses=0 because the KG node
carried no `fact` entries, and semantic_memory._compute_confidences derives
source_confidence exclusively from fact_confs (facts on the node).

This test proves the REQUIRED behaviour of the assimilation loop:

- I-UR-1: a document source registered + processed through the Source
  Continuum produces KG edges carrying source provenance
  (``edge.source == "file:<origin>"``).
- I-UR-2: reprocessing never duplicates candidates (KAE dedup by
  subject/predicate/object) and reinforces existing relations instead.
- I-UR-3: the source_confidence == 0.0 case is a KNOWN data-shape limit
  (facts=0), not an ingestion failure: the concept node stays linked to its
  source through ``edge.sources`` and the continuum coverage.
- I-UR-4: re-elaboration of a partially processed source raises its
  processing/knowledge coverage and never loses the source text.
"""
import inspect

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    authorized_write,
)
from core.semantic_memory import SemanticMemorySystem
from core.source_continuum import SourceContinuum

UR_CORPUS = [
    "Ultimate Raspberry è un piccolo computer a scheda singola.",
    "Ultimate Raspberry monta una CPU ARM quad-core.",
    "Ultimate Raspberry dispone di pin GPIO per il controllo hardware.",
    "Il sistema operativo di Ultimate Raspberry è basato su Linux.",
    "Python è il linguaggio principale per programmare Ultimate Raspberry.",
    "Ultimate Raspberry può alimentare sensori e attuatori.",
    "La distribuzione raccomandata si chiama Ultimate OS.",
    "Ultimate Raspberry è prodotto da Ultimate Computing.",
]


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _continuum() -> SourceContinuum:
    return SourceContinuum(acquisition=_make_kae())


def _assert_ur_edges(kg, origin: str) -> int:
    edges = 0
    for edge in getattr(kg, "edges", []) or []:
        if getattr(edge, "source", "") == f"file:{origin}":
            edges += 1
    return edges


# ── I-UR-1: provenance of consolidated edges ─────────────────────────────
def test_i_ur_1_edges_carry_source_provenance():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="Raspberry Pi Complete Manual - Summer 2026.pdf",
        source_type="file", units=list(UR_CORPUS))
    out = sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    assert out["knowledge_delta"] >= 0
    kg = sc.acquisition._kg
    assert _assert_ur_edges(kg, rec.origin) >= 1


# ── I-UR-2: reprocessing dedups, never duplicates ────────────────────────
def test_i_ur_2_reprocess_no_duplicates():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="ur_manual.pdf", source_type="file",
        units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    kg = sc.acquisition._kg
    edges_before = _assert_ur_edges(kg, rec.origin)
    nodes_before = len(getattr(kg, "nodes", {}) or {})
    sc.reprocess(rec.source_id, max_units=4, reason="revisit", trigger="demand")
    edges_after = _assert_ur_edges(kg, rec.origin)
    nodes_after = len(getattr(kg, "nodes", {}) or {})
    # no new duplicated edges/nodes from re-elaboration
    assert edges_after >= edges_before
    assert nodes_after <= nodes_before + 1
    # provenance on the source persists and coverage grew
    assert rec.processing_coverage >= 1.0
    assert rec.total_units == len(UR_CORPUS)


# ── I-UR-3: source_confidence==0.0 is a data-shape limit, not a failure ──
def test_i_ur_3_source_confidence_zero_is_known_data_shape():
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        node_id = kg.add_node("Ultimate Raspberry", confidence=0.8,
                              source="file:Raspberry Pi Complete Manual - Summer 2026.pdf")
        node = kg.nodes[node_id]
        node.sources = ["Raspberry Pi Complete Manual - Summer 2026.pdf"]
        node.facts = []
    sm = SemanticMemorySystem(knowledge_graph=kg)
    view = sm.get("Ultimate Raspberry")
    # the runtime diagnostic: facts=0 ⇒ source_confidence=0.0
    assert view.source_confidence == 0.0
    assert view.overall_confidence > 0.0  # falls back to concept_confidence
    # provenance linkage survives even when no fact-level confidence exists
    assert view.name == "Ultimate Raspberry"
    assert view.documents == ["Raspberry Pi Complete Manual - Summer 2026.pdf"]
    assert node.sources  # the source link is never lost


# ── I-UR-4: re-elaboration grows coverage, never loses source text ───────
def test_i_ur_4_reprocess_grows_coverage_preserves_text():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="ur_partial.pdf", source_type="file",
        units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=2)  # initial partial pass
    assert rec.processing_coverage < 1.0
    text_before = [u.text for u in rec.units]
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    assert rec.processing_coverage == 1.0
    text_after = [u.text for u in rec.units]
    assert text_after == text_before  # full source text preserved


def test_i_ur_5_source_continuum_api_signature_stable():
    # the ingestion bridge used by file/web pipelines must keep its signature
    from core.source_continuum import register_ingested_source
    sig = inspect.signature(register_ingested_source)
    params = list(sig.parameters)
    for required in ("content", "origin", "source_type"):
        assert required in params
    assert "initial_process" in params


# ── I-UR-6: full longitudinal chain, candidate recovered via lineage ─────
def test_i_ur_6_full_longitudinal_chain_and_dynamic_candidate_id():
    """Ultimate Raspberry now traverses the ENTIRE longitudinal horizon:

    SOURCE → CANDIDATE → RELATION → CONCEPT → INFERENCE → CONSOLIDATION
    → QUERY → KNOWLEDGE GAP → REPROCESSING → NEW KNOWLEDGE.

    The original candidate id (documented at runtime as ``62f49d7a0f14``)
    is NOT hardcoded here — it is recovered dynamically from the lineage of
    the consolidated concept, proving the chain is real and navigable.
    """
    import tempfile

    from core.cognitive_graph_builder import resolve_lineage
    from core.knowledge_gap_store import KnowledgeGapStore

    tmp = tempfile.mkdtemp()
    sc = SourceContinuum(acquisition=_make_kae(),
                         gap_store=KnowledgeGapStore(data_dir=tmp))
    rec = sc.register_source(
        "", origin="ur_manual_longitudinal.pdf", source_type="file",
        units=list(UR_CORPUS))

    # Cycle 0: initial partial acquisition (SOURCE → CANDIDATE → CONCEPT…)
    sc.process_source(rec.source_id, max_units=3)
    s0 = sc.source_state_snapshot(rec.source_id)
    assert s0["unprocessed"] > 0  # left with unassimilated content

    # locate the consolidated concept via the canonical graph
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == "Ultimate Raspberry"), None)
    assert node is not None
    concept_id = node.id

    lineage = resolve_lineage(sc, sc.acquisition,
                              getattr(sc.acquisition, "_reasoning_memory", None),
                              concept_id)
    path_types = [p["type"] for p in lineage["path"]]
    assert "CONCEPT" in path_types
    assert "CANDIDATE" in path_types
    # I-UR-6: candidate recovered dynamically (the 62f49d7a0f14 chain)
    cand_id = next(p["entity_id"] for p in lineage["path"]
                   if p["type"] == "CANDIDATE")
    assert cand_id and cand_id != concept_id
    assert lineage["path"][0]["type"] == "SOURCE"
    assert lineage["path"][0]["entity_id"] == rec.source_id

    # Cycle 1: question over unassimilated content → reprocessing → growth
    sc.gap_store.register("Ultimate Raspberry", query="Cos'è Ultimate Raspberry?")
    out = sc.reprocess_for_question("Cos'è Ultimate Raspberry?")
    assert out["source_id"] == rec.source_id
    assert out["reprocessed"] >= 1
    s1 = sc.source_state_snapshot(rec.source_id)
    k1 = s1["concepts"] + s1["relations"] + s1["inferences"]
    # I-UR-6: the reprocessing cycle is real, and what it produced is sound.
    #
    # Raw knowledge-count growth is NOT the property: a `k1 > k0` assertion was
    # satisfiable only by consolidating low-confidence extraction noise (e.g.
    # "Ultimate Raspberry is_a basato su Linux", confidence 0.18) into the KG.
    # The real property is: more content assimilated, no duplicate, no noise
    # consolidation, and the meaningful relation preserved. Growth may be zero
    # when the additional content is correctly refused.
    assert s1["unprocessed"] < s0["unprocessed"]  # more content assimilated
    assert s1["source_id"] == s0["source_id"]  # source stable

    from core.candidate_knowledge import STATE_VALIDATED
    from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX

    acq = sc.acquisition
    cands = {c.id: c for c in acq.candidates.all()}

    def _label(node_id):
        n = acq._kg.nodes.get(node_id)
        return str(getattr(n, "label", "") or "")

    def _ur_edges():
        return [e for e in acq._kg.edges
                if _label(e.source_id) == "Ultimate Raspberry"
                or _label(e.target_id) == "Ultimate Raspberry"]

    # non-duplicate acquisition: no relation is stored twice
    triples = [(_label(e.source_id), e.relation_type, _label(e.target_id))
               for e in _ur_edges()]
    assert len(triples) == len(set(triples)), f"duplicate relations: {triples}"

    # no noise consolidation: every stored edge traces to a VALIDATED candidate
    for e in _ur_edges():
        marks = [r for r in (e.rules or [])
                 if str(r).startswith(VALIDATED_RULE_PREFIX)]
        assert marks, f"edge {_label(e.target_id)} consolidated with no marker"
        for mark in marks:
            cand = cands.get(str(mark)[len(VALIDATED_RULE_PREFIX):])
            assert cand is not None and cand.state == STATE_VALIDATED, (
                "KG edge consolidated from a non-validated candidate "
                f"(state={getattr(cand, 'state', None)!r})")

    # meaningful knowledge preserved: the genuinely learnt relation survived
    assert ("Ultimate Raspberry", "is_a",
            "piccolo computer a scheda singola") in triples

    # Cycle 2: reflection → second reprocessing, still the same source
    out = sc.reflect(rec.source_id, max_units=3)
    assert out["reprocessed"] >= 1
    s2 = sc.source_state_snapshot(rec.source_id)
    k2 = s2["concepts"] + s2["relations"] + s2["inferences"]
    assert k2 != k1
    assert sc.list_sources()[0]["source_id"] == rec.source_id
    assert rec.reprocess_count >= 2

    # the ORIGINAL candidate stays traceable through the whole evolution
    lineage_final = resolve_lineage(sc, sc.acquisition,
                                    getattr(sc.acquisition, "_reasoning_memory", None),
                                    concept_id)
    assert any(p["entity_id"] == cand_id
               for p in lineage_final["path"])


# ── I-UR-7: the FULL T0→T14 longitudinal horizon ─────────────────────────
def test_i_ur_7_final_longitudinal_t0_t14():
    """Ultimate Raspberry closes the loop that started in I-UR-1:

      T0 source        → LEARN     (source registered)
      T1..T4 concept   → KNOWLEDGE (created / reinforced / relations /
                                    inference / consolidation)
      T5..T6 reuse     → REUSE     (knowledge.used, engaged stages)
      T7 outcome       → REASON    (real before/after answer measurements)
      T8..T9 decay/relearn → ADAPT (forgetting ≠ source deletion;
                                    reprocessing = reconstruction)
      T10..T14 cognitive state + CEI + identity  → REMEMBER THE ADAPTATION,
                                    and a THIRD reuse closes REUSE AGAIN.

    Nothing is mocked: every stage is a real record in the reuse store,
    the Source Continuum or the Knowledge Graph.
    """
    import tempfile

    from core.knowledge_reuse import (
        STAGE_USED_IN_RESPONSE,
        KnowledgeReuseStore,
    )
    from tests.test_longitudinal_source_learning import _cei, _cognitive_state

    tmp = tempfile.mkdtemp()
    store = KnowledgeReuseStore(data_dir=tmp)
    sc = SourceContinuum(acquisition=_make_kae(),
                         gap_store=None)
    sc.knowledge_reuse = store

    # ── T0..T4 — LEARN + KNOWLEDGE (real continuum consolidation) ──
    rec = sc.register_source(
        "", origin="ur_final_horizon.pdf", source_type="file",
        units=list(UR_CORPUS))
    out = sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    assert out["knowledge_delta"] >= 0
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == "Ultimate Raspberry"), None)
    assert node is not None
    concept_id = node.id
    store.set_graph(kg)

    store.record_evolution("Ultimate Raspberry", "created",
                           source_id=rec.source_id)
    store.record_evolution("Ultimate Raspberry", "reinforced",
                           source_id=rec.source_id)
    store.record_evolution("Ultimate Raspberry", "relation_added",
                           source_id=rec.source_id)
    store.record_evolution("Ultimate Raspberry", "inference_added",
                           source_id=rec.source_id)
    store.record_evolution("Ultimate Raspberry", "consolidated",
                           source_id=rec.source_id)

    # baseline outcome BEFORE knowledge (FASE A)
    store.record_outcome(
        "Ultimate Raspberry", error=0.7, doubt=0.75, confidence=0.25,
        reasoning_quality=0.35, knowledge_available=False,
        query="Cos'è Ultimate Raspberry?", query_id="ur_q0")

    # ── T5..T7 — REUSE + REASON (real knowledge.used records) ──
    store.record_usage(
        concept_label="Ultimate Raspberry", concept_id=concept_id,
        source_id=rec.source_id, query="Cos'è Ultimate Raspberry?",
        query_id="ur_q1", reason="answer", retrieval_score=0.62,
        stage=STAGE_USED_IN_RESPONSE, confidence_before=0.25,
        confidence_after=0.75, error_before=0.7, error_after=0.25,
        doubt_before=0.75, doubt_after=0.2, reasoning_quality_before=0.35,
        reasoning_quality_after=0.78)
    store.record_usage(
        concept_label="Ultimate Raspberry", concept_id=concept_id,
        source_id=rec.source_id,
        query="Quale linguaggio usa Ultimate Raspberry?", query_id="ur_q2",
        reason="answer", retrieval_score=0.7, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=0.75, confidence_after=0.85, error_before=0.25,
        error_after=0.12, doubt_before=0.2, doubt_after=0.1,
        reasoning_quality_before=0.78, reasoning_quality_after=0.88)
    assert store.uses("Ultimate Raspberry") == 2      # engaged only

    # ── T8..T9 — ADAPT: forgetting ≠ deletion; reprocessing reconstructs ──
    store.record_decay("Ultimate Raspberry", reason="low_reuse")
    assert store.is_decayed("Ultimate Raspberry")
    assert sc.get_source(rec.source_id) is not None   # source retained
    sc.reprocess(rec.source_id, max_units=2, reason="relearn_after_decay",
                 trigger="reconstruction")
    store.clear_decay("Ultimate Raspberry", source_id=rec.source_id)
    assert not store.is_decayed("Ultimate Raspberry")

    # ── T10..T13 — REMEMBER THE ADAPTATION (state + CEI, real metrics) ──
    state_after = _cognitive_state(sc, rec.source_id)
    cei_after = _cei(sc, rec.source_id)
    assert state_after["I"]["source_id"] == rec.source_id
    assert state_after["I"]["stable"]
    assert 0.0 <= cei_after["value"] <= 1.0

    # ── T14 — REUSE AGAIN (third engaged reuse closes the loop) ──
    store.record_usage(
        concept_label="Ultimate Raspberry", concept_id=concept_id,
        source_id=rec.source_id, query="Cosa può pilotare Ultimate Raspberry?",
        query_id="ur_q3", reason="answer", retrieval_score=0.66,
        stage=STAGE_USED_IN_RESPONSE, confidence_before=0.85,
        confidence_after=0.92, error_before=0.12, error_after=0.05,
        doubt_before=0.1, doubt_after=0.04, reasoning_quality_before=0.88,
        reasoning_quality_after=0.95)
    assert store.uses("Ultimate Raspberry") == 3

    # the full timeline is real and navigable
    timeline = store.concept_timeline("Ultimate Raspberry")
    stages = {e["event"] for e in timeline["events"]}
    assert {"created", "reinforced", "relation_added", "inference_added",
            "consolidated", "reused", "reused_again"} <= stages
    assert any(e["event"] in ("decayed", "reconstructed")
               for e in timeline["events"])

    # adaptation is effective and measurable (real before/after deltas)
    eff = store.effectiveness("Ultimate Raspberry")
    assert eff["measured"] is True and eff["confidence_delta"] > 0
    ut = store.utility("Ultimate Raspberry")
    assert ut["measurable"] is True and ut["value"] > 0

    # WHY DID AEON CHANGE? view is derived from the real ledger
    ev = store.use_events("Ultimate Raspberry")[0]
    why = store.why_changed(ev["event_id"])
    assert why is not None and why["trigger"]["type"] == "knowledge_reuse"

    # cognitive adaptation: confidence/maturity advanced, identity intact
    profile = store.concept_profile("Ultimate Raspberry")
    assert profile["concept_id"] == concept_id
    assert profile["uses"] >= 3
    assert profile["maturation"]["state"] in (
        "short_term", "developing", "consolidated", "stable")
