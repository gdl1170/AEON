"""FASE 5.2 — 5.2.B KnowledgeMemoryLevel + 5.2.F KnowledgeItem tracking fields.

The classification adapter labels memory entries without coupling to
consolidation; the KnowledgeItem gains optional linkage fields (identities
unchanged, no auto-promotion, no persisted-format change).
"""
from __future__ import annotations

from core.candidate_knowledge import STATE_PENDING, STATE_VALIDATED
from core.evolutionary_memory import KnowledgeItem, KnowledgeStatus
from core.fase52 import KnowledgeMemoryLevel, classify_memory_level


def test_classify_observed_for_low_confidence():
    assert classify_memory_level(0.3) == KnowledgeMemoryLevel.OBSERVED


def test_classify_learned_for_verified_high_confidence():
    assert classify_memory_level(0.9, verified=True) == KnowledgeMemoryLevel.LEARNED


def test_classify_acquired_for_pending_candidate():
    assert classify_memory_level(
        0.5, candidate_state=STATE_PENDING,
    ) == KnowledgeMemoryLevel.ACQUIRED


def test_classify_validated_only_when_kg_verified():
    assert classify_memory_level(
        0.9, verified=True, candidate_state=STATE_VALIDATED, kg_verified=True,
    ) == KnowledgeMemoryLevel.VALIDATED
    # high confidence + verified + candidate validated but NOT kg verified
    # must NOT become VALIDATED (the memory/consolidation distinction).
    assert classify_memory_level(
        0.9, verified=True, candidate_state=STATE_VALIDATED, kg_verified=False,
    ) in (KnowledgeMemoryLevel.LEARNED, KnowledgeMemoryLevel.OBSERVED)


def test_knowledge_item_tracking_fields_default():
    import numpy as np
    item = KnowledgeItem(
        id="x", content="c", embedding=np.array([0.0]),
        confidence=0.5, creation_time=0.0, last_access=0.0,
        access_count=0, source="file",
    )
    assert item.verified is False
    assert item.status == KnowledgeStatus.UNCERTAIN
    assert item.knowledge_state == "observation"
    assert item.entity_type == ""
    assert item.version == 1
    assert item.verification_count == 0
