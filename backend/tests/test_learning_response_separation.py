"""Architecture tests: separation of learning and response.

Invariants verified here:
  1. The response path (ask route, cognitive router) is read-only for the
     knowledge memories (Knowledge Graph, Episodic Memory, Reasoning
     Memory, Candidate store).
  2. The Knowledge Acquisition Engine is the only write gateway.
  3. No self-reinforcement: assistant answers never become knowledge
     directly; they only produce candidates awaiting validation.
  4. Reasoning Memory holds inference chains only (never recall events).
  5. Candidate lifecycle: pending -> validated | rejected | conflicting.
  6. Dynamic confidence model reacts to sources, conflicts and recency.
"""
import inspect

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
    conflict_penalty,
    dynamic_confidence,
    independent_sources_factor,
    recency_factor,
)
from core.episodic_memory import (
    EVENT_SYSTEM_ANSWER,
    EVENT_USER_QUESTION,
    EpisodicEvent,
    EpisodicMemory,
)
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.reasoning_memory import ReasoningMemory

# ── 1. Response path is read-only ──

def test_ask_route_has_no_kg_write_calls():
    from api.routes import ask
    src = inspect.getsource(ask._ask_sync)
    for forbidden in (
        "memory.store_experience(",
        "learning.process_learning(",
        ".add_turn(",
        "exp_replay.record_experience(",
    ):
        assert forbidden not in src, f"{forbidden} still present in _ask_sync"


def test_cognitive_router_response_path_is_write_free():
    from core import cognitive_router as cr
    src = inspect.getsource(cr.CognitiveRouter.process)
    for forbidden in (
        "analyze_and_learn(",
        'kind="recall"',
        "import_profile(",
        "consolidation.update_node(",
    ):
        assert forbidden not in src, f"{forbidden} still present in process()"


def test_reasoning_memory_rejects_recall_events():
    rm = ReasoningMemory()
    with pytest.raises(ValueError):
        rm.record("concept", "richiamato", kind="recall")


def test_response_path_records_episodic_via_acquisition():
    """The ask pipeline may only touch memories through the KAE."""
    from core.application import ask_service

    src = inspect.getsource(ask_service)
    assert "acquisition.record_episodic(" in src
    assert 'getattr(sm, "acquisition", None)' in src


# ── 2/3. KAE is the only writer; no self-reinforcement ──

def _kae_with_kg(**kwargs):
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    kwargs.setdefault("knowledge_graph", EnhancedKnowledgeGraph())
    return KnowledgeAcquisitionEngine(**kwargs)


def test_submit_candidate_does_not_write_kg():
    kae = _kae_with_kg()
    with _forbid_kg_writes(kae):
        candidate = kae.submit_candidate(
            "Roma", "is_a", "città",
            source="llm_answer", extraction_confidence=0.9,
        )
        assert candidate is not None
        assert candidate.state == STATE_PENDING


def test_candidate_is_pending_until_validated():
    kae = _kae_with_kg()
    candidate = kae.submit_candidate(
        "Roma", "is_a", "città",
        source="llm_answer", extraction_confidence=0.9,
    )
    assert candidate.state == STATE_PENDING
    assert kae.candidates.count(STATE_PENDING) == 1
    assert kae.candidates.count(STATE_VALIDATED) == 0


def test_validation_consolidates_high_confidence_candidate():
    kae = _kae_with_kg()
    candidate = kae.submit_candidate(
        "Roma", "is_a", "città",
        source="document", extraction_confidence=0.9,
        evidence=["Documento: Roma è una città"],
    )
    state = kae.validate_candidate(candidate.id)
    assert state == STATE_VALIDATED
    assert kae.candidates.get(candidate.id).state == STATE_VALIDATED
    assert kae.candidates.get(candidate.id).confidence >= 0.55
    node = kae._kg.find_node("Roma")
    assert node is not None
    assert len([e for e in kae._kg.edges if e.source_id == node.id]) == 1


def test_validation_rejects_low_confidence_llm_candidate():
    kae = _kae_with_kg()
    candidate = kae.submit_candidate(
        "Fatto", "has_property", "inventato",
        source="llm_answer", extraction_confidence=0.3,
    )
    state = kae.validate_candidate(candidate.id)
    assert state == STATE_REJECTED
    assert "threshold" in kae.candidates.get(candidate.id).state_reason


def test_validation_flags_conflict_with_consolidated_knowledge():
    # The contradiction must be DEMONSTRATED (R6/R7, certified 2026-09-25):
    # ``is_a`` is multi-valued, so two different classes are a conflict only
    # when the ontology declares them disjoint. Before that epic this test
    # passed on the superseded rule "same subject + same predicate + different
    # object". The ontology below states the fact the scenario relies on: a
    # city is not a village.
    from tests.semantic_fixtures import ontology_with_disjoint

    kae = _kae_with_kg(ontology=ontology_with_disjoint(("città", "villaggio")))
    kae.submit_candidate(
        "Roma", "is_a", "città",
        source="document", extraction_confidence=0.95,
    )
    kae.validate_pending()
    conflicting = kae.submit_candidate(
        "Roma", "is_a", "villaggio",
        source="document", extraction_confidence=0.95,
    )
    state = kae.validate_candidate(conflicting.id)
    assert state == STATE_CONFLICTING
    assert "consolidated knowledge" in kae.candidates.get(conflicting.id).state_reason
    # the consolidated claim is untouched and the conflicting one wrote no edge
    assert [e.relation_type for e in kae._kg.edges] == ["is_a"]


def test_two_compatible_classes_are_not_a_conflict():
    """Control: without declared disjointness the same pair is NOT a conflict
    (the certified multi-valued reading of ``is_a``)."""
    kae = _kae_with_kg()
    kae.submit_candidate(
        "Roma", "is_a", "città",
        source="document", extraction_confidence=0.95,
    )
    kae.validate_pending()
    second = kae.submit_candidate(
        "Roma", "is_a", "capitale",
        source="document", extraction_confidence=0.95,
    )
    assert kae.validate_candidate(second.id) != STATE_CONFLICTING


def test_correction_marks_candidates_obsolete():
    store = CandidateKnowledgeStore()
    c1 = CandidateKnowledge(subject="X", predicate="is_a", object="Y", state=STATE_PENDING)
    c2 = CandidateKnowledge(subject="X", predicate="is_a", object="Z", state=STATE_PENDING)
    store.add(c1)
    store.add(c2)
    assert store.mark_obsolete("is_a", subject="X") == 2
    assert store.get(c1.id).state == "obsolete"


def test_consolidation_writes_inference_chain_to_reasoning_memory():
    rm = ReasoningMemory()
    kae = _kae_with_kg(reasoning_memory=rm)
    candidate = kae.submit_candidate(
        "Roma", "is_a", "città",
        source="document", extraction_confidence=0.9,
        evidence=["documento: Roma è una città"],
    )
    kae.validate_candidate(candidate.id)
    entries = rm.all()
    assert len(entries) == 1
    assert entries[0].kind == "inference"
    assert entries[0].premises == ["documento: Roma è una città"]
    assert entries[0].conclusion == "Roma is_a città"


# ── 4. Reasoning Memory inference chains ──

def test_reasoning_entry_roundtrip_with_premises():
    rm = ReasoningMemory()
    entry = rm.record(
        "A", "A causa di B", kind="inference",
        premises=["B è vero"], rules=["modus_ponens"],
        conclusion="A è vero", sources=["src1"],
    )
    restored = ReasoningMemory.from_dict(rm.to_dict())
    e = restored.by_id(entry.id)
    assert e.premises == ["B è vero"]
    assert e.rules == ["modus_ponens"]
    assert e.conclusion == "A è vero"
    assert e.sources == ["src1"]


# ── 5. Episodic memory ──

def test_episodic_memory_records_conversation_events():
    em = EpisodicMemory()
    u = em.record(EVENT_USER_QUESTION, "Che cos'è Roma?", actor="user")
    _a = em.record(EVENT_SYSTEM_ANSWER, "Roma è una città.", actor="system")
    assert isinstance(u, EpisodicEvent)
    assert em.count(EVENT_USER_QUESTION) == 1
    assert em.count(EVENT_SYSTEM_ANSWER) == 1
    assert em.stats()["total"] == 2


def test_episodic_memory_roundtrip():
    em = EpisodicMemory()
    em.record(EVENT_USER_QUESTION, "Domanda", actor="user")
    em.record(EVENT_SYSTEM_ANSWER, "Risposta", actor="system", confidence=0.8)
    restored = EpisodicMemory.from_dict(em.to_dict())
    assert restored.count() == 2
    assert restored.recent(1)[0].actor == "system"


def test_episodic_trim_respects_max():
    em = EpisodicMemory(max_events=5)
    for i in range(10):
        em.record(EVENT_USER_QUESTION, f"q{i}", actor="user")
    assert em.count() == 5
    assert em.recent(1)[0].content == "q9"


# ── 6. Confidence model ──

def test_dynamic_confidence_prefers_reliable_sources():
    doc = dynamic_confidence(source="document", extraction_confidence=0.8,
                             independent_sources=3)
    llm = dynamic_confidence(source="llm_answer", extraction_confidence=0.8,
                             independent_sources=3)
    assert doc > llm


def test_dynamic_confidence_more_independent_sources_higher():
    low = dynamic_confidence(source="document", extraction_confidence=0.8,
                             independent_sources=1)
    high = dynamic_confidence(source="document", extraction_confidence=0.8,
                             independent_sources=4)
    assert high > low
    assert independent_sources_factor(4) > independent_sources_factor(1)


def test_dynamic_confidence_conflict_penalty():
    clean = dynamic_confidence(source="document", extraction_confidence=0.9)
    conflicted = dynamic_confidence(source="document", extraction_confidence=0.9,
                                    conflict_count=2)
    assert conflicted < clean
    assert conflict_penalty(0) == 1.0
    assert conflict_penalty(2) < conflict_penalty(0)


def test_dynamic_confidence_recency_decay():
    fresh = recency_factor(0.0)
    old = recency_factor(365 * 24 * 3600 * 10)  # 10 years
    assert fresh > old
    c_fresh = dynamic_confidence(source="document", extraction_confidence=0.9,
                                 age_seconds=0.0)
    c_old = dynamic_confidence(source="document", extraction_confidence=0.9,
                               age_seconds=365 * 24 * 3600 * 10)
    assert c_fresh > c_old


def test_confidence_stays_in_range():
    for kwargs in (
        {"source": "document", "extraction_confidence": 0.9,
         "independent_sources": 5},
        {"source": "llm_answer", "extraction_confidence": 0.1,
         "conflict_count": 10},
        {"source": "unknown_source", "extraction_confidence": 0.7},
    ):
        value = dynamic_confidence(**kwargs)
        assert 0.0 <= value <= 1.0


# ── Persistence ──

def test_candidate_store_roundtrip():
    store = CandidateKnowledgeStore()
    c = CandidateKnowledge(
        subject="Roma", predicate="is_a", object="città",
        source="document", state=STATE_VALIDATED, confidence=0.8,
    )
    store.add(c)
    restored = CandidateKnowledgeStore.from_dict(store.to_dict())
    r = restored.get(c.id)
    assert r is not None
    assert r.subject == "Roma"
    assert r.state == STATE_VALIDATED
    assert abs(r.confidence - 0.8) < 1e-6


# ── Helpers ──

class _forbid_kg_writes:
    def __init__(self, kae):
        self.kae = kae

    def __enter__(self):
        kg = self.kae._kg
        assert kg is not None
        self._patched = []
        for method in ("add_node", "add_edge", "relate", "add_concept"):
            if hasattr(kg, method):
                self._patched.append((kg, method, getattr(kg, method)))
                def raiser(*args, _m=method, **kwargs):
                    raise AssertionError(f"KG write attempted via {_m}")
                setattr(kg, method, raiser)

    def __exit__(self, *exc):
        for kg, method, original in self._patched:
            setattr(kg, method, original)
        return False
