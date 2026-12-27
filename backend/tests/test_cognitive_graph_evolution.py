"""End-to-end SOURCE → CANDIDATE → CONCEPT → RELATION → INFERENCE test using
the real "Ultimate Raspberry" probe corpus.

Proves the canonical event chain (I-UR-*):
    I-UR-1 source identifiable (src_*)
    I-UR-2 candidate linked to source via provenance.source_id
    I-UR-3 concept linked to candidate (KG edge ``rules``)
    I-UR-4 relation visible in the graph model
    I-UR-5 inference visible and traceable
    I-UR-6 consolidation state reflected in the node
    I-UR-7 source_confidence 0.0 is never fabricated
    I-UR-8 reprocessing produces a new event
    I-UR-9 events reach the shared bus (what SSE forwards)
"""
from __future__ import annotations

from core.cognitive_graph_builder import build_cognitive_graph, resolve_lineage
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.event_bus import EventBus
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.reasoning_memory import ReasoningMemory
from core.source_continuum import SourceContinuum

UR_PROBE = (
    "Ultimate Raspberry is a test concept. It has properties A, B and C. "
    "The GPIO pins allow hardware control."
)
UR_ORIGIN = "ultimate_raspberry_probe.pdf"

CANONICAL_FIELDS = {
    "event_id", "timestamp", "source_id", "entity_id", "entity_type",
    "previous_state", "new_state", "confidence", "provenance",
}


def _harness():
    event_bus = EventBus()
    kae = KnowledgeAcquisitionEngine(
        knowledge_graph=EnhancedKnowledgeGraph(),
        reasoning_memory=ReasoningMemory(),
        event_bus=event_bus,
    )
    sc = SourceContinuum(acquisition=kae, event_bus=event_bus)
    return sc, kae, event_bus


def _event_types(bus: EventBus) -> list:
    return [e.type for e in bus._history]


def test_i_ur_1_source_identifiable():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    assert rec.source_id.startswith("src_")
    assert sc.get_source(rec.source_id) is not None
    assert "source.acquired" in _event_types(bus)


def test_i_ur_2_candidate_linked_to_source():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    unit = rec.units[0]
    assert unit.candidates, "unit must record candidate ids"
    cid = unit.candidates[0]
    cand = kae.candidates.get(cid)
    assert cand is not None
    # provenance must carry the real continuum source_id
    assert cand.provenance and cand.provenance[0].source_id == rec.source_id


def test_i_ur_3_concept_linked_to_candidate():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    cid = rec.units[0].candidates[0]
    # a validated candidate must have produced a KG edge with rules
    # validated:<cid>, linking candidate → concepts
    found = False
    for edge in kae._kg.edges:
        if f"validated:{cid}" in list(getattr(edge, "rules", []) or []):
            found = True
            assert edge.source_id in kae._kg.nodes
            assert edge.target_id in kae._kg.nodes
    assert found, "no KG edge carries the validated:<candidate_id> rule"


def test_i_ur_4_relation_visible_in_graph_model():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    g = build_cognitive_graph(sc, kae, kae._reasoning_memory)
    rel_edges = [e for e in g["edges"] if e["type"] == "RELATION"]
    assert rel_edges, "graph model must contain RELATION edges"
    # the relation must be linked to a CANDIDATE (GROUNDS) and to CONCEPTS
    kinds = {e["type"] for e in g["edges"]}
    assert "GROUNDS" in kinds
    assert "RELATION" in kinds


def test_i_ur_5_inference_visible_and_traceable():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    g = build_cognitive_graph(sc, kae, kae._reasoning_memory)
    infs = [n for n in g["nodes"] if n["type"] == "INFERENCE"]
    assert infs, "graph model must contain INFERENCE nodes"
    # inference must carry the candidate id and be traceable to the source
    lineage = resolve_lineage(sc, kae, kae._reasoning_memory, infs[0]["entityId"])
    assert lineage.get("found")
    types = [p["type"] for p in lineage["path"]]
    assert "SOURCE" in types


def test_i_ur_6_consolidation_state_reflected_in_node():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    g = build_cognitive_graph(sc, kae, kae._reasoning_memory)
    concepts = [n for n in g["nodes"] if n["type"] == "CONCEPT"]
    assert concepts
    # consolidation_score is carried in metadata, not invented
    for n in concepts:
        assert "consolidation_score" in n["metadata"]


def test_i_ur_7_source_confidence_not_fabricated():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    g = build_cognitive_graph(sc, kae, kae._reasoning_memory)
    for n in g["nodes"]:
        # the graph model never fabricates a source_confidence; when the
        # underlying KG node has facts=0 the confidence stays as-is
        if n["type"] == "CONCEPT":
            node = kae._kg.nodes[n["entityId"]]
            assert n["confidence"] == round(float(node.confidence), 3)


def test_i_ur_8_reprocessing_produces_new_event():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE, "leftover unseen segment",
                                    "another leftover"])
    sc.process_source(rec.source_id, max_units=1)  # only first unit processed
    before = len(bus._history)
    out = sc.reprocess(rec.source_id, max_units=1, reason="revisit",
                       trigger="demand")
    assert out.get("reprocessed") == 1
    types = _event_types(bus)
    assert "reprocessing.started" in types
    assert "reprocessing.completed" in types
    assert len(bus._history) > before


def test_i_ur_9_events_carry_canonical_payload():
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin=UR_ORIGIN, source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    relevant = [e for e in bus._history
                if e.type in ("candidate.created", "candidate.validated",
                              "relation.created", "inference.created",
                              "knowledge.consolidated", "concept.created")]
    assert relevant, "no canonical evolution events published"
    for e in relevant:
        assert CANONICAL_FIELDS.issubset(set(e.data.keys())), e.type
        if e.type.startswith("candidate.") or e.type in (
                "relation.created", "inference.created",
                "knowledge.consolidated", "concept.created"):
            assert e.data.get("source_id") == rec.source_id, e.type


def test_reinforced_candidate_emits_canonical_chain():
    """A re-processed source whose candidates already exist (independent
    source confirmation) still surfaces the real canonical chain via
    candidate.reinforced + consolidation events — never fabricated."""
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin="first.pdf", source_type="file",
                             units=[UR_PROBE])
    sc.process_source(rec.source_id, max_units=1)
    rec2 = sc.register_source("", origin="second.pdf", source_type="file",
                              units=[UR_PROBE])
    sc.process_source(rec2.source_id, max_units=1)
    types = _event_types(bus)
    assert "candidate.reinforced" in types
    assert types.count("knowledge.consolidated") >= 1
    assert types.count("relation.created") >= 1


def test_unprocessed_backlog_real():
    """The 'not yet assimilated' is real: unseen segments stay visible."""
    sc, kae, bus = _harness()
    rec = sc.register_source("", origin="mixed.pdf", source_type="file",
                             units=[UR_PROBE, "completely unrelated leftover",
                                    "another unseen segment"])
    sc.process_source(rec.source_id, max_units=1)
    from core.source_continuum import UNRESOLVED_STATES
    unresolved = [u for u in rec.units
                  if u.state in UNRESOLVED_STATES]
    assert unresolved, "unseen units must remain unresolved (never lost)"
