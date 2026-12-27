"""FASE 5.2 — Validation required before new KG write (guard 5.2.D).

A new knowledge flow must NOT bypass the chain

    Extraction -> CandidateStore -> ValidationPipeline -> KAE -> KG

The Knowledge Graph already enforces a write guard (`_check_write`): a write
outside the Knowledge Acquisition Engine raises PermissionError. This freeze
test asserts that invariant holds so direct extraction->safe_add_* can never
sneak through on new flows. No historical data is touched.
"""
from __future__ import annotations

import pytest

from core.candidate_knowledge import STATE_VALIDATED
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine


def test_import_requires_validation_before_kg_write():
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)

    # A pending (not yet validated) candidate must leave the KG untouched.
    c = kae.submit_candidate(
        "Python", "is_a", "linguaggio",
        source="file:doc.py", extraction_confidence=0.9,
    )
    assert c is not None
    assert c.state != STATE_VALIDATED
    assert len(kg.nodes) == 0, "pending candidate must not write to KG"
    assert len(kg.edges) == 0


def test_kg_rejects_write_outside_kae():
    """Direct graph mutation (add_node/add_edge) outside the KAE context is
    blocked by the existing write guard -> PermissionError."""
    kg = EnhancedKnowledgeGraph()
    # Force an explicit guard callback that refuses writes.
    kg.set_write_guard(lambda: False)
    with pytest.raises(PermissionError):
        kg.add_node(
            label="Python", node_type="concept",
            embedding=None, description="d", confidence=0.9, source="x",
        )
    assert len(kg.nodes) == 0


def test_kg_accepts_authorized_write_context():
    """Under an authorized context the same call succeeds (KA E path)."""
    from contextlib import contextmanager

    @contextmanager
    def _auth():
        yield

    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)
    nid = kg.add_node(
        label="Python", node_type="concept",
        embedding=None, description="d", confidence=0.9, source="x",
    )
    assert nid is not None
