"""FASE 5.3.B — Provenance end-to-end check.

Every future consolidation must remain traceable to its source:

    CandidateStore -> candidate_id -> ValidationResult -> KAE -> KG
    -> KnowledgeState

The chain must preserve:
  * candidate.source
  * provenance (source/url/excerpt ...)
  * validation_source (the KG `validated:<candidate_id>` tag)

If an element of the chain is missing (no candidate chain, not validated,
no KG write), consolidation must stay at 0.
"""
from __future__ import annotations

from core.candidate_knowledge import CandidateKnowledgeStore, Provenance
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_state import KnowledgeStateBuilder


def test_validated_chain_keeps_source_and_provenance():
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        "Python", "is_a", "linguaggio",
        source="file:doc.py", extraction_confidence=0.9,
        provenance=[Provenance(source="file:doc.py", excerpt="guida linguaggio")],
    )
    assert kae.validate_candidate(c.id) == "validated"

    # 1. candidate retains source
    assert c.source == "file:doc.py"
    # 2. provenance retained on the candidate
    assert c.provenance and c.provenance[0].source == "file:doc.py"
    # 3. validation_source = the KG validated tag, keyed by candidate_id
    edges = [e for e in getattr(kg, "edges", [])]
    assert len(edges) == 1
    rules = getattr(edges[0], "rules", None) or []
    assert any(r == f"validated:{c.id}" for r in rules)
    # 4. provenance propagated onto the KG edge sources
    edge_sources = getattr(edges[0], "sources", None) or []
    assert edge_sources, "edge must carry provenance sources"
    assert edge_sources[0].get("source") == "file:doc.py"

    ks = KnowledgeStateBuilder.build(
        "python", candidate_store=kae.candidates, knowledge_graph=kg)
    assert ks.consolidation > 0


def test_consolidation_zero_without_candidate_chain():
    """No CandidateStore chain, no KG -> consolidation 0."""
    kg = EnhancedKnowledgeGraph()
    store = CandidateKnowledgeStore()
    ks = KnowledgeStateBuilder.build(
        "python", candidate_store=store, knowledge_graph=kg)
    assert ks.consolidation == 0.0
    assert ks.acquisition == 0.0


def test_consolidation_zero_when_candidate_not_validated():
    """Candidate submitted but never validated -> consolidation 0."""
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    kae.submit_candidate(
        "Python", "is_a", "linguaggio",
        source="file:doc.py", extraction_confidence=0.9,
        provenance=[Provenance(source="file:doc.py", excerpt="e")],
    )
    ks = KnowledgeStateBuilder.build(
        "python", candidate_store=kae.candidates, knowledge_graph=kg)
    assert ks.consolidation == 0.0


def test_consolidation_zero_when_kg_write_failed():
    """Candidate VALIDATED but the KG write was blocked (no kg attached) ->
    no verified relation exists -> consolidation stays 0."""
    kae = KnowledgeAcquisitionEngine(knowledge_graph=None)
    c = kae.submit_candidate(
        "Python", "is_a", "linguaggio",
        source="file:doc.py", extraction_confidence=0.9,
        provenance=[Provenance(source="file:doc.py", excerpt="e")],
    )
    assert kae.validate_candidate(c.id) == "validated"
    # Candidate validated in the store...
    assert kae.candidates.validated() == 1
    # ...but no KG was written -> nothing to trace -> consolidation 0.
    ks = KnowledgeStateBuilder.build(
        "python", candidate_store=kae.candidates, knowledge_graph=None)
    assert ks.consolidation == 0.0
    assert ks.validation > 0.0
