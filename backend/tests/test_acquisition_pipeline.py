"""Integration tests for the acquisition pipeline (file -> candidate -> KG).

Objective: valid extracted candidates from uploaded documents must reach the
Knowledge Graph. Regression coverage for the bug where the file path submitted
candidates but never validated them (Validated=0) and for document-level
preventive deduplication (same doc uploads must not create new candidates).

Constraints honoured: the test exercises only the public KAE API and the file
pipeline; it does not modify Router, KnowledgeState, CompetenceEngine,
SelfKnowledge or the KAE write-guard.
"""
import uuid

import pytest

from core.candidate_knowledge import STATE_VALIDATED, CandidateKnowledge
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.file_knowledge_pipeline import process_file_into_knowledge
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

DOC = """# Trading Strategy

## Introduction
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days to compute the
momentum signal.

The core hypothesis is that prices that have moved strongly upward tend to
continue moving upward. Traders exit the position when the momentum decays.

## Risk
Risk management limits the maximum drawdown to 10 percent. The trend
following approach reduces volatility compared to buying and holding.
"""


def _engine():
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    return kae


def test_upload_document_validates_candidates_into_kg():
    kae = _engine()
    summary = process_file_into_knowledge(
        content=DOC,
        filename="strategy_doc.py",
        provenance_registry=type(
            "Reg", (), {"record_many": lambda *a, **k: len(a[1])}
        )(),
        acquisition=kae,
    )
    assert summary["success"] is True
    assert summary["candidates_submitted"] > 0
    assert summary["candidates_validated"] > 0
    assert kae.candidates.total() > 0
    assert kae.candidates.validated() > 0
    assert kae.candidates.validated() == kae.candidates.total()
    assert kae.candidates.rejected() == 0


def test_pipeline_creates_nodes_relations_and_consolidates():
    kae = _engine()
    process_file_into_knowledge(
        content=DOC,
        filename="strategy_doc.py",
        provenance_registry=None,
        acquisition=kae,
    )
    assert len(kae._kg.nodes) > 0, "no Knowledge Graph nodes created"
    assert len(kae._kg.edges) > 0, "no Knowledge Graph relations created"
    assert kae.candidates.validated() > 0
    assert kae.candidates.validated() == kae.candidates.total()


def test_same_document_does_not_create_new_candidates_on_second_upload():
    kae = _engine()
    first = process_file_into_knowledge(
        content=DOC, filename="strategy_doc.py",
        provenance_registry=None, acquisition=kae,
    )
    n_candidates = kae.candidates.total()
    n_access = sum(c.access_count for c in kae.candidates.all())
    assert n_candidates > 0

    second = process_file_into_knowledge(
        content=DOC, filename="strategy_doc.py",
        provenance_registry=None, acquisition=kae,
    )
    assert kae.candidates.total() == n_candidates, (
        "re-upload must not create new candidates"
    )
    assert second["candidates_submitted"] == 0
    assert second["candidates_duplicated"] > 0
    assert sum(c.access_count for c in kae.candidates.all()) > n_access, (
        "access_count must increase on re-encounter"
    )


def test_dedup_touches_same_fingerprint_candidate():
    kae = _engine()
    c = kae.submit_candidate(
        "Roma", "is_a", "città",
        source="file:doc.py", extraction_confidence=0.9,
    )
    assert c.fingerprint
    fp = c.fingerprint
    found = kae.candidates.find_by_fingerprint(fp)
    assert found is not None and found.id == c.id
    before = c.access_count
    assert kae.candidates.touch(c.id, source_hit=True) is True
    assert c.access_count == before + 1


def test_from_dict_roundtrip_preserves_dedup_counters():
    kae = _engine()
    c = kae.submit_candidate(
        "Python", "is_a", "linguaggio",
        source="file:notebook.py", extraction_confidence=0.9,
    )
    d = c.to_dict()
    assert d["fingerprint"] == c.fingerprint
    assert d["access_count"] == c.access_count
    assert d["source_hits"] == c.source_hits
    c2 = CandidateKnowledge.from_dict(d)
    assert c2.fingerprint == c.fingerprint
    assert c2.access_count == c.access_count
    assert c2.source_hits == c.source_hits