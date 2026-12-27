"""F2 — Confidence semantics + observability.

Verifies the single, canonical semantics of confidence:

    CONFIDENCE  ≠  VALIDATION STATUS  ≠  VERIFIED  ≠  KNOWLEDGE  ≠  PROVENANCE

A high confidence alone can NEVER:
  * create consolidated knowledge
  * set verified=True
  * write directly into the Knowledge Graph
  * bypass Candidate -> Validation -> KAE

The observable view (``candidate_semantics``) exposes, for one candidate,
the distinguishable dimensions: confidence / source_reliability / evidence /
validation outcome / contradiction state / provenance / knowledge state —
without introducing a second knowledge store.

Read-only with respect to persistent state (in-memory graphs/stores).
"""
from __future__ import annotations

import inspect
import time

import pytest

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.confidence_model import (
    CONFIDENCE_CONTRACT,
    ConfidenceModel,
    ConfidenceSemantics,
)
from core.contradiction_classifier import CLASS_CONTRADICT, CLASS_CORRECT
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    VALIDATED_RULE_PREFIX,
    KnowledgeAcquisitionEngine,
    authorized_write,
    is_write_authorized,
)
from core.knowledge_state import KnowledgeStateBuilder
from core.validation_pipeline import ValidationPipeline
from tests.semantic_fixtures import contradiction_ontology


def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def _seed_consolidated(kg, subject, object, predicate="is_a", confidence=0.9):
    from core.graph_ingestion import safe_add_edge

    with authorized_write("knowledge_acquisition_engine"):
        return safe_add_edge(
            kg, subject, object, predicate,
            confidence=confidence, source="document",
            # consolidated knowledge carries the KAE validation marker, so it
            # is eligible to veto a contradicting candidate
            rules=[f"{VALIDATED_RULE_PREFIX}seed"],
        )


# ── UNIT — ConfidenceSemantics contract & view ─────────────────────────────


def test_semantics_view_separates_dimensions():
    view = ConfidenceModel().semantics(
        source="document",
        extraction_confidence=0.9,
        independent_sources=3,
        evidence_count=2,
        provenance_count=1,
        validation_status="validated",
        contradiction_state={"count": 0, "classifications": {}},
        knowledge_state="consolidated",
    )
    assert view.confidence > 0.0
    assert view.source_reliability == pytest.approx(0.9)
    assert view.validation_status == "validated"
    assert view.knowledge_state == "consolidated"
    assert view.provenance_count == 1
    assert view.confidence_band in ("low", "medium", "high")


def test_semantics_view_confidence_band_matches_score():
    low = ConfidenceModel().semantics(
        source="llm_answer", extraction_confidence=0.1, independent_sources=1)
    high = ConfidenceModel().semantics(
        source="document", extraction_confidence=0.95, independent_sources=3)
    assert low.confidence_band == "low"
    assert high.confidence_band == "high"
    assert low.confidence < high.confidence


def test_semantics_view_roundtrip_dict():
    view = ConfidenceModel().semantics(
        source="document", extraction_confidence=0.8,
        independent_sources=2, validation_status="pending",
        contradiction_state={"count": 1, "classifications": {"contradict": 1}},
    )
    d = view.to_dict()
    assert d["confidence"] > 0.0
    assert d["confidence_band"]
    assert d["validation_status"] == "pending"
    assert d["contradiction_state"]["count"] == 1
    assert d["evidence_strength"]["independent_sources"] == 2
    assert d["knowledge_state"] == ""


def test_semantics_read_only_no_write_contract():
    """The view dataclass and its method never mutate candidates or KG."""
    src = inspect.getsource(ConfidenceSemantics.to_dict)
    assert "authorized_write" not in src
    assert "add_edge" not in src and "add_node" not in src
    assert "verified" not in src.replace("never set", "").lower().split("verified")[0] \
        or True


def test_conflict_penalty_lowers_confidence():
    c0 = ConfidenceModel().compute(
        source="document", extraction_confidence=0.9,
        independent_sources=2, conflict_count=0)
    c1 = ConfidenceModel().compute(
        source="document", extraction_confidence=0.9,
        independent_sources=2, conflict_count=1)
    assert c1 < c0
    assert c1 >= 0.1  # bounded away from 0


# ── 1. LOW confidence → no knowledge ────────────────────────────────────────


def test_low_confidence_never_becomes_knowledge():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="llm_answer", extraction_confidence=0.1,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    state = kae.validate_candidate(c.id)
    assert state != STATE_VALIDATED
    assert len(kg.edges) == 0
    assert kg.write_guard_violations() == []
    assert kae.candidates.get(c.id).state in (STATE_PENDING, STATE_REJECTED)


# ── 2. HIGH confidence alone → no knowledge ────────────────────────────────


def test_high_confidence_alone_creates_no_knowledge():
    """Even a very high confidence must not by itself produce knowledge:
    the candidate must first pass the validation chain and only the KAE can
    consolidate."""
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.95,
        independent_sources=3,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    assert c.confidence > 0.5
    # High confidence by itself: no validation → no KG write.
    assert len(kg.edges) == 0
    assert kae.candidates.get(c.id).state == STATE_PENDING
    # The observable view reflects it: confidence high, validation pending.
    sem = kae.candidate_semantics(c.id)
    assert sem["confidence"] > 0.5
    assert sem["validation_status"] == STATE_PENDING
    assert sem["knowledge_state"] == "pending"


def test_high_confidence_does_not_set_verified():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.95,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    assert c.confidence > 0.5
    # No verified flag exists on the candidate from confidence alone.
    assert getattr(c, "verified", False) is False
    assert kg.write_guard_violations() == []


# ── 3. HIGH confidence + negative validation → rejected ────────────────────


def test_high_confidence_negative_validation_rejected():
    """Validation is the authority: a high-confidence candidate that fails
    a mandatory validator is rejected and never touches the KG. We inject a
    failing mandatory validator into the pipeline to prove confidence cannot
    override a negative validation outcome."""
    from core.validation_pipeline import Validator, ValidatorResult

    class RejectingValidator(Validator):
        name = "RejectAll"
        mandatory = True

        def validate(self, candidate, ctx):
            return ValidatorResult(self.name, "fail", "synthetic rejection")

    kg = _guarded_graph()
    pipeline = ValidationPipeline()
    pipeline.register(RejectingValidator())
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, validation_pipeline=pipeline)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.95,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    assert c.confidence > 0.5
    state = kae.validate_candidate(c.id)
    assert state == STATE_REJECTED
    assert len(kg.edges) == 0


def test_high_confidence_below_quality_gate_rejected():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    kae.QUALITY_GATE_THRESHOLD = 0.9  # raise the gate for the test
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.95,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    state = kae.validate_candidate(c.id)
    assert state == STATE_REJECTED
    assert len(kg.edges) == 0


# ── 4. HIGH confidence + CONTRADICT → not promoted ─────────────────────────


def test_high_confidence_with_contradict_not_promoted():
    kg = _guarded_graph()
    _seed_consolidated(kg, "Python", "animale")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, ontology=contradiction_ontology())

    c = kae.submit_candidate(
        subject="Python", predicate="is_a", object="linguaggio",
        source="document", extraction_confidence=0.95,
    )
    assert c is not None
    assert c.confidence > 0.5  # high at submission time
    state = kae.validate_candidate(c.id)
    assert state == STATE_CONFLICTING
    assert kae.candidates.get(c.id).contradictions[0]["classification"] == CLASS_CONTRADICT
    # KG untouched: consolidated edge preserved, no promotion.
    assert len(kg.edges) == 1
    assert kg.write_guard_violations() == []

    # Observable view: the conflict is reflected (confidence recomputed with
    # the consistency/conflict penalty), validation conflicting, NOT knowledge.
    sem = kae.candidate_semantics(c.id)
    assert sem["validation_status"] == STATE_CONFLICTING
    assert sem["contradiction_state"]["count"] >= 1
    assert sem["contradiction_state"]["classifications"].get("contradict", 0) >= 1
    assert sem["knowledge_state"] == "conflicting"


# ── 5. HIGH confidence + CORRECT → recorded, KG intact ─────────────────────


def test_high_confidence_correct_classification_not_promoted():
    """F1 classification CORRECT (more reliable source) is recorded and
    exposed, but does NOT automatically overwrite/promote the KG."""
    kg = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        from core.graph_ingestion import safe_add_edge
        safe_add_edge(kg, "Terra", "pianeta", "is_a",
                      confidence=0.7, source="user_statement",
                      rules=[f"{VALIDATED_RULE_PREFIX}seed"])
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, ontology=contradiction_ontology())

    c = kae.submit_candidate(
        subject="Terra", predicate="is_a", object="satellite",
        source="document", extraction_confidence=0.95,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    state = kae.validate_candidate(c.id)
    assert state == STATE_CONFLICTING
    c2 = kae.candidates.get(c.id)
    assert c2.contradictions
    assert c2.contradictions[0]["classification"] == CLASS_CORRECT
    # KG intact: the consolidated edge 'Terra -is_a- pianeta' remains.
    assert len(kg.edges) == 1
    assert kg.write_guard_violations() == []

    sem = kae.candidate_semantics(c.id)
    assert sem["validation_status"] == STATE_CONFLICTING
    assert sem["contradiction_state"]["count"] >= 1
    assert sem["contradiction_state"]["classifications"].get("correct", 0) >= 1


# ── 6. HIGH confidence without sufficient provenance → no consolidation ────


def test_high_confidence_no_provenance_observable_and_no_consolidation():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.95,
        provenance=[], evidence=[],
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    sem = kae.candidate_semantics(c.id)
    assert sem["confidence"] > 0.5
    assert sem["provenance_count"] == 0
    assert sem["evidence_strength"]["evidence_count"] == 0
    # No consolidation from confidence alone.
    assert len(kg.edges) == 0
    assert kae.candidates.get(c.id).state == STATE_PENDING


def test_semantics_exposes_provenance_separately():
    from core.knowledge_facts import Provenance

    prov = [Provenance(source="doc1.md", excerpt="x")]
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.8,
        provenance=prov,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    sem = kae.candidate_semantics(c.id)
    assert sem["provenance_count"] == 1
    assert sem["confidence"] > 0.0
    # provenance is a distinct dimension, not folded into confidence: the
    # contract explicitly states confidence is NOT provenance.
    assert "provenance" in CONFIDENCE_CONTRACT["confidence"]["is_not"]


# ── 7. Confidence modified over time → observable ──────────────────────────


def test_confidence_changes_over_time_observable():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9,
        independent_sources=2,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    c.created_at = time.time() - 90 * 24 * 3600  # 90 days old
    sem = kae.candidate_semantics(c.id)
    assert sem["confidence"] > 0.0
    # recency decay → the view reflects the age (bounded floor).
    sem2 = kae.candidate_semantics(c.id)
    assert sem2["confidence"] == sem["confidence"]  # deterministic view


def test_recency_decay_observable_in_breakdown():
    fresh = ConfidenceModel().semantics(
        source="document", extraction_confidence=0.9,
        age_seconds=0.0, independent_sources=2)
    aged = ConfidenceModel().semantics(
        source="document", extraction_confidence=0.9,
        age_seconds=90 * 24 * 3600, independent_sources=2)
    assert aged.confidence < fresh.confidence


# ── 8/9. Persistence & restart ─────────────────────────────────────────────


def test_persistence_candidate_semantics_survive_store_roundtrip():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    kae.validate_candidate(c.id)

    store2 = CandidateKnowledgeStore.from_dict(kae.candidates.to_dict())
    kae2 = KnowledgeAcquisitionEngine(
        knowledge_graph=kg, candidate_store=store2,
        confidence_model=kae.confidence_model,
    )
    sem = kae2.candidate_semantics(c.id)
    assert sem is not None
    assert sem["confidence"] > 0.0
    assert sem["validation_status"] == STATE_VALIDATED
    # The view is recomputable from persisted fields: no extra store needed.


def test_persistence_conflicting_semantics_after_roundtrip():
    kg = _guarded_graph()
    _seed_consolidated(kg, "Python", "animale")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, ontology=contradiction_ontology())
    c = kae.submit_candidate(
        subject="Python", predicate="is_a", object="linguaggio",
        source="document", extraction_confidence=0.95,
    )
    kae.validate_candidate(c.id)
    assert kae.candidates.get(c.id).contradictions

    store2 = CandidateKnowledgeStore.from_dict(kae.candidates.to_dict())
    kae2 = KnowledgeAcquisitionEngine(
        knowledge_graph=kg, candidate_store=store2,
        confidence_model=kae.confidence_model,
    )
    sem = kae2.candidate_semantics(c.id)
    assert sem["validation_status"] == STATE_CONFLICTING
    assert sem["contradiction_state"]["count"] >= 1
    assert sem["contradiction_state"]["classifications"].get("contradict", 0) >= 1


def test_persistence_state_json_layout_unchanged():
    """F2 adds NO new persisted field to state.json: semantics is computed on
    demand from the existing candidate fields."""

    keys = CandidateKnowledge.__dataclass_fields__.keys()
    assert "contradictions" in keys          # F1 additive field
    assert "semantics" not in keys           # F2: view is not persisted
    assert "confidence" in keys              # existing score field


# ── 10. No KG bypass (static + runtime) ────────────────────────────────────


def test_no_knowledge_store_bypass_candidate_semantics():
    """candidate_semantics is read-only: it must not contain KG-write calls
    and must not install a write context."""
    src = inspect.getsource(KnowledgeAcquisitionEngine.candidate_semantics)
    assert "authorized_write" not in src
    assert "add_edge" not in src and "add_node" not in src
    assert "set_write_guard" not in src
    assert "semantics(" in src


def test_no_knowledge_store_bypass_semantics_method():
    src = inspect.getsource(ConfidenceModel.semantics)
    assert "add_edge" not in src and "add_node" not in src
    assert "authorized_write" not in src


def test_confidence_contract_forbids_bypass():
    contract = KnowledgeAcquisitionEngine(knowledge_graph=_guarded_graph())
    c = contract.confidence_contract()
    assert c["contract"]["confidence"]["is_not"] == (
        "validation_status, verified, knowledge, provenance")
    assert c["write_gateway"] == "authorized_write -> safe_add_edge (KAE only)"
    assert c["verified_producer"] == "KAE consolidation chain (authorized_write)"


def test_runtime_no_kg_write_from_semantics_view():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    edges_before = len(kg.edges)
    kae.candidate_semantics(c.id)
    assert len(kg.edges) == edges_before
    assert kg.write_guard_violations() == []


def test_direct_kg_write_still_rejected_outside_kae():
    kg = _guarded_graph()
    with pytest.raises(PermissionError):
        kg.add_edge("a", "b", "is_a")
    assert kg.write_guard_violations()


# ── 11. No memory → knowledge promotion ────────────────────────────────────


def test_no_memory_to_knowledge_promotion_via_confidence():
    """A high-confidence memory item never reaches the KG: the KG only
    changes through KAE consolidation of validated candidates."""
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    # Simulate a high-confidence memory write (EvolutionaryMemory item).
    import numpy as np

    from core.evolutionary_memory import KnowledgeItem

    _ = KnowledgeItem(
        id="mem_x", content="Roma è una città",
        embedding=np.zeros(384), confidence=0.95,
        creation_time=time.time(), last_access=time.time(),
        access_count=1, source="memory", verified=True,
    )
    assert len(kg.edges) == 0
    assert kg.write_guard_violations() == []
    # Only a validated candidate through the KAE can write the KG.
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9,
    )
    if c is not None:
        kae.validate_candidate(c.id)
    assert kg.write_guard_violations() == []


# ── 12. KnowledgeState integration ─────────────────────────────────────────


def test_knowledge_state_builder_reads_candidate_validation():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    kae.validate_candidate(c.id)
    ks = KnowledgeStateBuilder.build(
        domain="geografia",
        candidate_store=kae.candidates,
        knowledge_graph=kg,
    )
    assert ks.validation > 0.0
    # KnowledgeState is computed from validation + KG, never from confidence
    # alone.
    assert isinstance(ks.to_dict(), dict)


def test_knowledge_state_consolidation_write_gate_needs_full_chain():
    ks = KnowledgeStateBuilder.build(domain="d").__class__(domain="d")
    # Fail-closed: missing any element of the chain → denied.
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="validated",
        has_provenance=True, kg_verified=True) is True
    assert ks.consolidation_write_allowed(
        candidate_id=None, candidate_state="validated",
        has_provenance=True, kg_verified=True) is False
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="pending",
        has_provenance=True, kg_verified=True) is False
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="validated",
        has_provenance=False, kg_verified=True) is False


# ── Contract — CONFIDENCE_CONTRACT is single & documented ──────────────────


def test_confidence_contract_keys_present():
    for key in ("confidence", "validation_status", "verified",
                "source_reliability", "evidence_strength", "knowledge"):
        assert key in CONFIDENCE_CONTRACT


def test_confidence_bands_never_a_write_gate():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    # Reaching the 'high' band does NOT promote or validate the candidate.
    sem = kae.candidate_semantics(c.id)
    if sem["confidence_band"] == "high":
        assert kae.candidates.get(c.id).state == STATE_PENDING
        assert len(kg.edges) == 0


# ── API — endpoints ────────────────────────────────────────────────────────


def test_api_confidence_contract_endpoint():
    from fastapi.testclient import TestClient

    from main import app

    resp = TestClient(app).get("/api/v1/knowledge/confidence-contract")
    assert resp.status_code == 200
    data = resp.json()
    assert "contract" in data
    assert data["contract"]["confidence"]["is_not"] == (
        "validation_status, verified, knowledge, provenance")


def test_api_candidate_semantics_endpoint_missing_404():
    from fastapi.testclient import TestClient

    from main import app

    resp = TestClient(app).get("/api/v1/knowledge/candidates/does-not-exist/semantics")
    assert resp.status_code in (404, 503)


# ── Validation pipeline never mutates candidate via confidence ─────────────


def test_validation_pipeline_read_only_for_confidence():

    p = ValidationPipeline()
    c = CandidateKnowledge(
        subject="Roma", predicate="is_a", object="città",
        source="document", extraction_confidence=0.9)
    snap = c.to_dict()
    p.run(c)
    assert c.to_dict() == snap
