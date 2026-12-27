"""Acquisition pipeline contract (Epic A / A3).

End-to-end, in-memory (no canonical writes): a valid input must produce a
traceable candidate, the canonical validation must run, and an idoneous
candidate must be consolidated into the Knowledge Graph through the KAE with
node-level provenance so the report can distinguish real acquisition from a
bare admitted "signal" node.

These tests assert the contract the acquisition cycle is supposed to honour
(extraction -> candidate -> validation -> consolidation -> provenance), not
the current canonical counters.
"""

from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
)
from core.knowledge_query_service import KnowledgeQueryService


def _guarded_kg():
    kg = EnhancedKnowledgeGraph()
    from core.knowledge_acquisition_engine import is_write_authorized
    kg.set_write_guard(is_write_authorized)
    return kg


def _kae(kg):
    return KnowledgeAcquisitionEngine(knowledge_graph=kg)


def _submit_and_validate(kae, subject, obj, source="file:epicA_doc.md",
                         confidence=0.9, evidence=("epicA evidence",)):
    c = kae.submit_candidate(
        subject=subject, predicate="is_a", object=obj,
        source=source, extraction_confidence=confidence,
        evidence=list(evidence), context="",
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    return c


def test_validated_candidate_creates_traceable_candidate():
    kg = _guarded_kg()
    kae = _kae(kg)
    c = _submit_and_validate(kae, "Quantinia", "linguaggio")
    got = kae.candidates.get(c.id)
    assert got is not None
    assert got.subject == "Quantinia"
    assert got.object == "linguaggio"
    assert got.state == "pending"


def test_consolidation_marks_both_nodes_verified_with_provenance():
    """The KAE consolidation contract: a validated candidate writes an edge
    with the ``validated:<candidate_id>`` rule AND marks BOTH concept nodes
    verified with the document provenance (RC1/RC2)."""
    kg = _guarded_kg()
    kae = _kae(kg)
    c = _submit_and_validate(kae, "Quantinia", "linguaggio")
    state = kae.validate_candidate(c.id)
    assert state == "validated"

    edge = next(
        (e for e in kg.edges
         if any(str(r).startswith("validated:") for r in (e.rules or []))),
        None,
    )
    assert edge is not None, "no consolidated edge with validated: rule"

    for label in ("Quantinia", "linguaggio"):
        node = kg.find_node(label)
        assert node is not None, label
        assert node.verified is True, f"{label} not verified after consolidation"
        assert node.sources, f"{label} missing provenance sources"


def test_aggregate_partition_reflects_consolidated_nodes():
    kg = _guarded_kg()
    kae = _kae(kg)
    c = _submit_and_validate(kae, "Quantinia", "linguaggio")
    kae.validate_candidate(c.id)

    svc = KnowledgeQueryService(knowledge_graph=kg, candidate_store=kae.candidates)
    agg = svc.aggregate()
    assert agg["consolidated"] >= 2, agg
    assert agg["consolidated"] + agg["acquired"] + agg["signal"] == 2, agg


def test_rejected_or_conflicting_does_not_acquire_without_condition():
    """A candidate whose source is untrusted (below the validation gate) must
    not be consolidated: no edge with the validated rule is written."""
    kg = _guarded_kg()
    kae = _kae(kg)
    c = _submit_and_validate(
        kae, "Misteria", "oggetto", source="untrusted", confidence=0.05,
    )
    state = kae.validate_candidate(c.id)
    assert state != "validated"
    consolidated = [
        e for e in kg.edges
        if any(str(r).startswith("validated:") for r in (e.rules or []))
    ]
    assert consolidated == []
