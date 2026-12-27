"""FASE 5.2 — memory.consolidated != KnowledgeState.consolidation.

Freeze test: a document may enrich memory/familiarity WITHOUT producing any
KnowledgeState consolidation. `KnowledgeState.consolidation` may only move
through the chain:

    Extraction -> CandidateStore -> ValidationPipeline -> KAE
    -> KG verified -> KnowledgeState

A plain memory item (high confidence + verified=True in ConsolidatedMemory)
must NOT by itself raise KnowledgeState.consolidation.
"""
from __future__ import annotations

import numpy as np

from core.candidate_knowledge import CandidateKnowledgeStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.knowledge_state import KnowledgeStateBuilder


def test_high_confidence_memory_does_not_consolidate_knowledge_state():
    mem = EvolutionaryMemory()
    item = KnowledgeItem(
        id="mem_1",
        content="A high confidence memory fragment without validation.",
        embedding=np.zeros(64),
        confidence=0.95,
        creation_time=1000.0,
        last_access=1000.0,
        access_count=1,
        source="file:doc.py",
        verified=True,
    )
    mem.consolidated.add(item)
    assert "mem_1" in mem.consolidated.items
    assert item.verified is True

    kg = EnhancedKnowledgeGraph()
    store = CandidateKnowledgeStore()
    ks = KnowledgeStateBuilder.build(
        domain="trading",
        candidate_store=store,
        knowledge_graph=kg,
    )
    assert ks.consolidation == 0.0, (
        "memory.consolidated (confidence+verified) must not raise "
        "KnowledgeState.consolidation"
    )
    assert ks.acquisition == 0.0


def test_memory_store_and_knowledge_state_are_distinct():
    mem = EvolutionaryMemory()
    for i in range(3):
        mem.consolidated.add(KnowledgeItem(
            id=f"mem_{i}", content=f"fragment {i}",
            embedding=np.zeros(64), confidence=0.9,
            creation_time=float(i), last_access=float(i),
            access_count=1, source="file:a.py", verified=True,
        ))
    assert len(mem.consolidated.items) == 3
    # A real validated candidate is needed for consolidation.
    store = CandidateKnowledgeStore()
    kg = EnhancedKnowledgeGraph()
    ks = KnowledgeStateBuilder.build(
        domain="d", candidate_store=store, knowledge_graph=kg)
    assert ks.consolidation == 0.0
