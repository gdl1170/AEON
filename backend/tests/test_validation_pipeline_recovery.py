"""FASE-5 recovery tests: CandidateKnowledge -> ValidationResult VALIDATED
-> KAE -> Knowledge Graph verified -> KnowledgeState.

The metric `validated > 0` must be REAL: a real CandidateKnowledge plus a
ValidationResult(status=VALIDATED), KAE processing and a verified
KG node/relation. The ground truth only ever increases through an actual
validated candidate + KAE consolidation.

The second upload of the exact same document must be idempotent at the
candidate level: no new candidates, no new validated, only access_count
increment (preventive deduplication by stable content fingerprint).

Constraints honoured: this file exercises only the public KAE API and the
file knowledge pipeline. It does NOT modify Router, KnowledgeState,
KnowledgeObject, CognitiveRouter, SelfKnowledge, CompetenceEngine,
KnowledgeComposer, the KG write-guard or any public API.
"""
from __future__ import annotations

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.file_knowledge_pipeline import process_file_into_knowledge
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_state import KnowledgeStateBuilder

# English document: extraction predicates are English copulas (see
# knowledge_extraction); the same DOC used by test_acquisition_pipeline.py.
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


class _Provenance:
    def __init__(self):
        self.count = 0

    def record_many(self, labels, **kwargs):
        self.count += len(labels)
        return len(labels)


def _engine():
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    return kae


def test_candidate_reaches_validation():
    kae = _engine()
    res = process_file_into_knowledge(
        content=DOC,
        filename="validation_doc.py",
        provenance_registry=_Provenance(),
        acquisition=kae,
    )
    assert res["success"] is True
    assert res["candidates_submitted"] > 0
    assert res["candidates_validated"] > 0
    assert kae.candidates.total() > 0
    assert kae.candidates.validated() > 0


def test_python_document_becomes_acquired():
    kae = _engine()
    process_file_into_knowledge(
        content=DOC,
        filename="validation_doc.py",
        provenance_registry=_Provenance(),
        acquisition=kae,
    )
    ks = KnowledgeStateBuilder.build(
        domain="trading",
        candidate_store=kae.candidates,
        knowledge_graph=kae._kg,
    )
    assert ks.acquisition > 0.0, "Acquisition must be > 0 after a validated KG write"


def test_no_consolidation_without_validation():
    kae = _engine()
    # Store a candidate directly WITHOUT going through validation: the store
    # must not mark it consolidated and the KG must stay empty.
    c = kae.submit_candidate(
        "Roma", "is_a", "citta",
        source="file:a.py", extraction_confidence=0.95,
    )
    assert c is not None
    assert kae.candidates.validated() == 0

    ks = KnowledgeStateBuilder.build(
        domain="geografia",
        candidate_store=kae.candidates,
        knowledge_graph=kae._kg,
    )
    # No validated candidate -> nothing may be consolidated on memory
    # confidence alone.
    assert ks.consolidation == 0.0, "consolidation must stay 0 without VALIDATION"
    assert len(kae._kg.nodes) == 0
    assert len(kae._kg.edges) == 0


def test_duplicate_document_is_idempotent():
    kae = _engine()
    _first = process_file_into_knowledge(
        content=DOC,
        filename="validation_doc.py",
        provenance_registry=_Provenance(),
        acquisition=kae,
    )
    n_candidates = kae.candidates.total()
    n_validated = kae.candidates.validated()
    assert n_candidates > 0

    second = process_file_into_knowledge(
        content=DOC,
        filename="validation_doc.py",
        provenance_registry=_Provenance(),
        acquisition=kae,
    )
    assert second["candidates_submitted"] == 0, "re-upload must not create new candidates"
    assert second["candidates_duplicated"] > 0
    assert kae.candidates.total() == n_candidates
    assert kae.candidates.validated() == n_validated


def test_validation_result_reaches_kg():
    kae = _engine()
    res = process_file_into_knowledge(
        content=DOC,
        filename="validation_doc.py",
        provenance_registry=_Provenance(),
        acquisition=kae,
    )
    assert res["success"] is True
    assert res["candidates_validated"] > 0
    assert len(kae._kg.nodes) > 0, "validated candidates must create KG nodes"
    assert len(kae._kg.edges) > 0, "validated candidates must create KG relations"
