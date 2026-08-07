"""FASE 5.3.E — KnowledgeState integrity.

`KnowledgeState.consolidation` may only be produced by the full chain:

    Extraction -> CandidateStore -> ValidationPipeline -> KAE
    -> KG verified -> KnowledgeState

Scenarios:
  A) memory.consolidated present, CandidateStore empty  -> consolidation 0
  B) candidate present, not validated                  -> consolidation 0
  C) candidate VALIDATED, KG not verified              -> consolidation 0
  D) candidate VALIDATED, KG verified                  -> consolidation > 0
"""
from __future__ import annotations

import numpy as np

from core.candidate_knowledge import (
    STATE_VALIDATED,
    CandidateKnowledgeStore,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_state import KnowledgeStateBuilder


def _memory_item(conf=0.8, verified=True):
    return KnowledgeItem(
        id="mem_x", content="fragment", embedding=np.zeros(64),
        confidence=conf, creation_time=1.0, last_access=1.0,
        access_count=1, source="file:a.py", verified=verified,
    )


def test_consolidation_requires_full_chain():
    # ── A) memory present, CandidateStore empty ──
    mem = EvolutionaryMemory()
    mem.consolidated.add(_memory_item(conf=0.95, verified=True))
    kg = EnhancedKnowledgeGraph()
    store = CandidateKnowledgeStore()
    ks = KnowledgeStateBuilder.build("d", candidate_store=store, knowledge_graph=kg)
    assert ks.consolidation == 0.0

    # ── B) candidate present, not validated ──
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    kae.submit_candidate(
        "Py", "is_a", "lingua", source="file:doc.py", extraction_confidence=0.9)
    ks = KnowledgeStateBuilder.build("d", candidate_store=kae.candidates, knowledge_graph=kg)
    assert ks.consolidation == 0.0

    # ── C) candidate VALIDATED, KG not verified (KG write blocked) ──
    kae2 = KnowledgeAcquisitionEngine(knowledge_graph=None)
    c = kae2.submit_candidate(
        "Py", "is_a", "lingua", source="file:doc.py", extraction_confidence=0.9)
    assert kae2.validate_candidate(c.id) == "validated"
    assert kae2.candidates.validated() == 1
    ks = KnowledgeStateBuilder.build("d", candidate_store=kae2.candidates, knowledge_graph=None)
    assert ks.consolidation == 0.0

    # ── D) candidate VALIDATED, KG verified ──
    kae3 = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    c = kae3.submit_candidate(
        "Py", "is_a", "lingua", source="file:doc.py", extraction_confidence=0.9)
    assert kae3.validate_candidate(c.id) == "validated"
    kg3 = kae3._kg
    assert len(getattr(kg3, "edges", [])) > 0
    ks = KnowledgeStateBuilder.build("d", candidate_store=kae3.candidates, knowledge_graph=kg3)
    assert ks.consolidation > 0.0


def test_validation_metric_distinct_from_consolidation():
    """A validated-but-unconsolidated candidate has validation>0 yet
    consolidation=0: the two metrics are orthogonal."""
    kae = KnowledgeAcquisitionEngine(knowledge_graph=None)
    c = kae.submit_candidate(
        "Py", "is_a", "lingua", source="file:doc.py", extraction_confidence=0.9)
    assert kae.validate_candidate(c.id) == "validated"
    ks = KnowledgeStateBuilder.build("d", candidate_store=kae.candidates, knowledge_graph=None)
    assert ks.validation > 0.0
    assert ks.consolidation == 0.0


def test_familiarity_never_drives_consolidation():
    """Familiarity (profile exposure) may be >0 while consolidation stays 0."""
    from types import SimpleNamespace
    profile = SimpleNamespace(
        to_dict=lambda: {"counts": {"documenti": 10, "competenze": 5},
                         "sources": ["a.py"], "examples": ["x"],
                         "source_documents": ["a.py"]})
    store = CandidateKnowledgeStore()
    kg = EnhancedKnowledgeGraph()
    ks = KnowledgeStateBuilder.build("d", profile=profile, candidate_store=store, knowledge_graph=kg)
    assert ks.familiarity > 0.0
    assert ks.consolidation == 0.0