"""FASE 5.17 — cognitive metric integrity contracts.

These tests intentionally distinguish extractor observations from authoritative
candidate/KG state. They do not manufacture counts.
"""
from core.candidate_knowledge import STATE_PENDING, STATE_VALIDATED, CandidateKnowledgeStore
from core.cognitive.knowledge_summarizer import KnowledgeSummary
from core.knowledge_query_service import KnowledgeQueryService


def test_extraction_only_never_becomes_candidate_or_validated():
    summary = KnowledgeSummary(new_concepts=[{"label": "rete", "is_emergent": True}])
    axes = summary.to_dict()["acquisition"]
    assert axes["signal"] == 1
    assert axes["candidate"] == 0
    assert axes["validated"] == 0


def test_candidate_and_validated_are_store_states():
    store = CandidateKnowledgeStore()
    # Constructing the store is not enough: no candidate means no count.
    assert store.count() == 0
    assert store.validated() == 0


def test_query_service_uses_candidate_store_not_concept_flags():
    store = CandidateKnowledgeStore()
    view = KnowledgeQueryService(candidate_store=store).aggregate()
    assert view["candidate"] == 0
    assert view["validated"] == 0
    assert view["consolidated"] == 0
    assert view["consolidation_level"] == 0.0


def test_high_confidence_memory_is_not_authoritative():
    summary = KnowledgeSummary(
        new_concepts=[{"label": "rete", "confidence": 0.99, "is_emergent": False}],
        consolidated_knowledge=[{"statement": "rete stabile", "confidence": 0.99}],
    )
    axes = summary.to_dict()["acquisition"]
    assert axes["validated"] == 0
    assert axes["acquired"] == 0
    assert axes["consolidated"] == 0


def test_candidate_store_roundtrip_preserves_state_counts():
    from core.candidate_knowledge import CandidateKnowledge
    store = CandidateKnowledgeStore()
    item = CandidateKnowledge("AEON", "uses", "validation", source="test")
    store.add(item)
    restored = CandidateKnowledgeStore.from_dict(store.to_dict())
    assert restored.count(STATE_PENDING) == 1
    assert restored.validated() == 0
    restored.update_state(item.id, STATE_VALIDATED)
    assert restored.validated() == 1
