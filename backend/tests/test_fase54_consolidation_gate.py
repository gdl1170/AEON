"""FASE 5.4.E — Consolidation safety gate.

`KnowledgeState.consolidation_write_allowed()` requires ALL of:
  * candidate_id
  * candidate_state == VALIDATED
  * provenance present
  * KG verified

If ANY element is missing → deny (False). KnowledgeState remains the single
authority for consolidation writes.
"""
from __future__ import annotations

from core.candidate_knowledge import STATE_PENDING, STATE_VALIDATED
from core.knowledge_state import KnowledgeState


def _gate(**kw) -> bool:
    return KnowledgeState(domain="d").consolidation_write_allowed(**kw)


def test_gate_allows_full_chain():
    assert _gate(
        candidate_id="c1",
        candidate_state=STATE_VALIDATED,
        has_provenance=True,
        kg_verified=True,
    ) is True


def test_gate_denies_without_candidate_id():
    assert _gate(
        candidate_id=None,
        candidate_state=STATE_VALIDATED,
        has_provenance=True,
        kg_verified=True,
    ) is False


def test_gate_denies_without_validated_state():
    assert _gate(
        candidate_id="c1",
        candidate_state=STATE_PENDING,
        has_provenance=True,
        kg_verified=True,
    ) is False


def test_gate_denies_without_provenance():
    assert _gate(
        candidate_id="c1",
        candidate_state=STATE_VALIDATED,
        has_provenance=False,
        kg_verified=True,
    ) is False


def test_gate_denies_without_kg_verified():
    assert _gate(
        candidate_id="c1",
        candidate_state=STATE_VALIDATED,
        has_provenance=True,
        kg_verified=False,
    ) is False


def test_gate_denies_when_only_memory_evidence():
    """High confidence + verified memory WITHOUT the chain is denied."""
    assert _gate(
        candidate_id=None,
        candidate_state=None,
        has_provenance=False,
        kg_verified=False,
    ) is False
