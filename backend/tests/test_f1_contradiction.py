"""F1 — Contradiction as a cognitive state (§16 taxonomy).

Tests the contradiction classification capability built on the canonical
pipeline:

    Information → Candidate → Validation → [CONFLICT] → KAE → conflicting
                                                              │
                                                              ▼
                                                    ContradictionRecord

The write-guard invariants must hold: the classifier and the KAE hook never
mutate the Knowledge Graph outside ``authorized_write("knowledge_acquisition_engine")``, never promote
memory to knowledge, and never overwrite consolidated knowledge.

Read-only with respect to persistent state (in-memory graphs/stores).
"""
from __future__ import annotations

import pytest

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.contradiction_classifier import (
    CLASS_CONFIRM,
    CLASS_CONTRADICT,
    CLASS_CORRECT,
    CLASS_EXTEND,
    CLASS_IRRELEVANT,
    CLASS_OBSOLETE,
    CLASS_UPDATE,
    ContradictionClassifier,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    VALIDATED_RULE_PREFIX,
    KnowledgeAcquisitionEngine,
    authorized_write,
    is_write_authorized,
)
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


# ── UNIT — classifier taxonomy ────────────────────────────────────────────


def test_classifier_confirm_same_spo():
    d = ContradictionClassifier().classify(
        candidate_id="c1", subject="Python", predicate="is_a",
        object="linguaggio", source="document",
        consolidated_label="linguaggio", consolidated_relation="is_a",
        consolidated_confidence=0.8, consolidated_source="document",
    )
    assert d.classification == CLASS_CONFIRM


def test_classifier_contradict_comparable_sources():
    d = ContradictionClassifier().classify(
        candidate_id="c2", subject="Python", predicate="is_a",
        object="linguaggio", source="user_statement",
        consolidated_label="animale", consolidated_relation="is_a",
        consolidated_confidence=0.8, consolidated_source="document",
    )
    assert d.classification == CLASS_CONTRADICT


def test_classifier_correct_more_reliable():
    d = ContradictionClassifier().classify(
        candidate_id="c3", subject="Terra", predicate="orbita_attorno",
        object="Sole", source="document",
        consolidated_label="Luna", consolidated_relation="orbita_attorno",
        consolidated_confidence=0.7, consolidated_source="user_statement",
    )
    assert d.classification == CLASS_CORRECT


def test_classifier_obsolete_temporal():
    d = ContradictionClassifier().classify(
        candidate_id="c4", subject="Versione", predicate="attuale",
        object="la 2.0", source="document", context="oggi la versione 2.0",
        consolidated_label="la 1.0", consolidated_relation="attuale",
        consolidated_confidence=0.7, consolidated_source="user_statement",
    )
    assert d.classification == CLASS_OBSOLETE


def test_classifier_update_uncertain():
    d = ContradictionClassifier().classify(
        candidate_id="c6", subject="Piano", predicate="e_in",
        object="forse in corso", source="user_statement",
        consolidated_label="fase finale", consolidated_relation="e_in",
        consolidated_confidence=0.7, consolidated_source="document",
    )
    assert d.classification == CLASS_UPDATE


def test_classifier_extend_more_specific():
    d = ContradictionClassifier().classify(
        candidate_id="c7", subject="Python", predicate="is_a",
        object="linguaggio di programmazione", source="document",
        consolidated_label="linguaggio", consolidated_relation="is_a",
        consolidated_confidence=0.8, consolidated_source="document",
    )
    assert d.classification == CLASS_EXTEND


def test_classifier_irrelevant_no_overlap():
    d = ContradictionClassifier().classify(
        candidate_id="c5", subject="Gatto", predicate="mangia",
        object="pesce", source="document",
        consolidated_label="Milano", consolidated_relation="capitale_di",
        consolidated_confidence=0.9, consolidated_source="document",
    )
    assert d.classification == CLASS_IRRELEVANT


def test_classifier_decision_carries_provenance():
    d = ContradictionClassifier().classify(
        candidate_id="c8", subject="Python", predicate="is_a",
        object="linguaggio", source="document",
        consolidated_label="animale", consolidated_relation="is_a",
        consolidated_confidence=0.8, consolidated_source="document",
    )
    rec = d.to_dict()
    assert rec["candidate_id"] == "c8"
    assert rec["consolidated_label"] == "animale"
    assert rec["reason"]
    assert rec["created_at"] > 0
    assert rec["auto"] is True


# ── UNIT — store additive field & roundtrip ───────────────────────────────


def test_candidate_contradictions_roundtrip():
    store = CandidateKnowledgeStore()
    c = CandidateKnowledge(subject="S", predicate="P", object="O", source="document")
    store.add(c)
    store.record_contradiction(c.id, {"classification": CLASS_CONTRADICT, "reason": "x"})
    restored = CandidateKnowledgeStore.from_dict(store.to_dict())
    c2 = restored.get(c.id)
    assert c2.contradictions and c2.contradictions[0]["classification"] == CLASS_CONTRADICT
    assert restored.contradiction_count() == 1


def test_candidate_contradictions_bounded():
    store = CandidateKnowledgeStore()
    c = CandidateKnowledge(subject="S", predicate="P", object="O", source="document")
    store.add(c)
    for i in range(30):
        store.record_contradiction(c.id, {"classification": CLASS_CONTRADICT, "i": i})
    assert len(c.contradictions) == 20


def test_candidate_no_contradictions_by_default():
    store = CandidateKnowledgeStore()
    c = CandidateKnowledge(subject="S", predicate="P", object="O", source="document")
    store.add(c)
    assert c.contradictions == []
    assert store.contradiction_count() == 0


# ── INTEGRATION — KAE conflict flow ───────────────────────────────────────


def test_kae_conflicting_candidate_gets_classified_record():
    kg = _guarded_graph()
    _seed_consolidated(kg, "Python", "animale")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, ontology=contradiction_ontology())

    c = kae.submit_candidate(
        subject="Python", predicate="is_a", object="linguaggio",
        source="document", extraction_confidence=0.7,
    )
    assert c is not None
    state = kae.validate_candidate(c.id)
    assert state == STATE_CONFLICTING
    c2 = kae.candidates.get(c.id)
    assert c2.contradictions
    assert c2.contradictions[0]["classification"] == CLASS_CONTRADICT
    assert c2.contradictions[0]["consolidated_label"] == "animale"


def test_kae_non_conflicting_candidate_has_no_contradiction():
    kg = _guarded_graph()
    _seed_consolidated(kg, "Italia", "nazione")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)

    c = kae.submit_candidate(
        subject="Francia", predicate="is_a", object="nazione",
        source="document", extraction_confidence=0.7,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    kae.validate_candidate(c.id)
    c2 = kae.candidates.get(c.id)
    assert c2.contradictions == []


# ── NEGATIVE — write-guard / no bypass ────────────────────────────────────


def test_negative_classifier_never_writes_kg():
    kg = _guarded_graph()
    _seed_consolidated(kg, "Python", "animale")
    n_before = len(kg.edges)
    ContradictionClassifier().classify(
        candidate_id="c9", subject="Python", predicate="is_a",
        object="linguaggio", source="document",
        consolidated_label="animale", consolidated_relation="is_a",
        consolidated_confidence=0.8, consolidated_source="document",
    )
    assert len(kg.edges) == n_before
    assert kg.write_guard_violations() == []


def test_negative_kae_conflict_path_does_not_mutate_kg():
    kg = _guarded_graph()
    _seed_consolidated(kg, "Python", "animale")
    edges_before = len(kg.edges)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        subject="Python", predicate="is_a", object="linguaggio",
        source="document", extraction_confidence=0.7,
    )
    kae.validate_candidate(c.id)
    assert len(kg.edges) == edges_before  # no new edge added
    assert kg.write_guard_violations() == []  # no guard bypass


def test_negative_no_memory_to_knowledge_promotion():
    """F1 never promotes memory into the KG: the only KG mutation path is
    the KAE consolidation (authorized_write)."""
    kg = _guarded_graph()
    _seed_consolidated(kg, "Python", "animale")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, ontology=contradiction_ontology())
    c = kae.submit_candidate(
        subject="Python", predicate="is_a", object="linguaggio",
        source="document", extraction_confidence=0.7,
    )
    kae.validate_candidate(c.id)
    # The conflicting candidate must stay conflicting; nothing was promoted.
    assert kae.candidates.get(c.id).state == STATE_CONFLICTING
    assert kg.write_guard_violations() == []


# ── PERSISTENCE — contradiction records survive store roundtrip ───────────


def test_persistence_contradictions_survive_store_roundtrip():
    store = CandidateKnowledgeStore()
    c = CandidateKnowledge(subject="S", predicate="P", object="O", source="document")
    store.add(c)
    store.record_contradiction(c.id, {
        "classification": CLASS_OBSOLETE, "consolidated_label": "old",
        "created_at": 1234.5,
    })
    store2 = CandidateKnowledgeStore.from_dict(store.to_dict())
    c2 = store2.get(c.id)
    assert c2.contradictions[0]["classification"] == CLASS_OBSOLETE
    assert c2.contradictions[0]["created_at"] == 1234.5


# ── INVARIANT — write gateway untouched ───────────────────────────────────


def test_invariant_direct_kg_write_still_rejected():
    kg = _guarded_graph()
    with pytest.raises(PermissionError):
        kg.add_node("X", node_type="concept")
    assert kg.write_guard_violations()
