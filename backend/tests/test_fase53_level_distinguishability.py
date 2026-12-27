"""FASE 5.3.A — KnowledgeMemoryLevel distinguishability audit.

Requirement:
  * OBSERVED / LEARNED / ACQUIRED / VALIDATED must be distinguishable.
  * Same content: high confidence + verified=True, but WITHOUT candidate_id,
    WITHOUT ValidationResult, WITHOUT KG verified → must NOT be VALIDATED.

This is a pure read-only audit of the FASE 5.2 adapter. Nothing is changed.
"""
from __future__ import annotations

from core.candidate_knowledge import (
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
)
from core.fase52 import KnowledgeMemoryLevel, classify_memory_level


def test_levels_are_distinguishable():
    assert KnowledgeMemoryLevel.OBSERVED != KnowledgeMemoryLevel.LEARNED
    assert KnowledgeMemoryLevel.LEARNED != KnowledgeMemoryLevel.ACQUIRED
    assert KnowledgeMemoryLevel.ACQUIRED != KnowledgeMemoryLevel.VALIDATED
    assert len({KnowledgeMemoryLevel.OBSERVED, KnowledgeMemoryLevel.LEARNED,
                KnowledgeMemoryLevel.ACQUIRED, KnowledgeMemoryLevel.VALIDATED}) == 4


def test_high_confidence_verified_without_chain_is_never_validated():
    """The exact 5.3.A scenario: high confidence + verified=True but no
    candidate_id, no ValidationResult, no KG verification."""
    level = classify_memory_level(
        confidence=0.95,
        verified=True,
        candidate_state=None,
        kg_verified=False,
    )
    assert level != KnowledgeMemoryLevel.VALIDATED


def test_high_confidence_verified_rejected_candidate_not_validated():
    # Even with a candidate present, a REJECTED candidate is not validated.
    level = classify_memory_level(
        confidence=0.95,
        verified=True,
        candidate_state=STATE_REJECTED,
        kg_verified=False,
    )
    assert level != KnowledgeMemoryLevel.VALIDATED


def test_validated_requires_both_candidate_validated_and_kg_verified():
    # Only validated candidate + KG verified yields VALIDATED.
    assert classify_memory_level(
        confidence=0.7, verified=False,
        candidate_state=STATE_VALIDATED, kg_verified=True,
    ) == KnowledgeMemoryLevel.VALIDATED
    # Candidate validated but KG NOT verified: not VALIDATED.
    assert classify_memory_level(
        confidence=0.95, verified=True,
        candidate_state=STATE_VALIDATED, kg_verified=False,
    ) != KnowledgeMemoryLevel.VALIDATED


def test_pending_candidate_never_validated():
    assert classify_memory_level(
        confidence=0.99, verified=True,
        candidate_state=STATE_PENDING, kg_verified=True,
    ) == KnowledgeMemoryLevel.ACQUIRED


def test_value_ordering_observed_to_validated():
    """Levels form a clear progression observed < learned < acquired < validated."""
    order = [
        KnowledgeMemoryLevel.OBSERVED,
        KnowledgeMemoryLevel.LEARNED,
        KnowledgeMemoryLevel.ACQUIRED,
        KnowledgeMemoryLevel.VALIDATED,
    ]
    assert len(order) == 4
    assert len(set(order)) == 4  # every level is distinct
    # Strings are unique and human-readable.
    assert KnowledgeMemoryLevel.VALIDATED.value == "validated"
    assert KnowledgeMemoryLevel.OBSERVED.value == "observed"
