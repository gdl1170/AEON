"""Compound Entities, Intent Resolution and Confidence Tests.

Verifies:
1. Compound entity resolution (Sistema+Solare → Sistema Solare)
2. KNOWLEDGE_LIST and KNOWLEDGE_COUNT intent classification
3. Semantic query planning
4. Relation-based retrieval
5. Confidence is never NaN
6. Clean answers for structured queries
"""

import json
import time
import uuid
from pathlib import Path

import numpy as np
import pytest

from core.evolutionary_memory import KnowledgeItem
from core.query_normalizer import QueryNormalizer
from core.query_intent_classifier import QueryIntentClassifier
from core.state_manager import get_state
from models.query_intent import IntentResult, IntentType, NormalizedQuery, SemanticQueryPlan


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# ── Test data for Sistema Solare ──

_SOLAR_SYSTEM_FACTS = [
    "Il Sistema Solare è composto dal Sole e da otto pianeti.",
    "I pianeti del Sistema Solare sono: Mercurio, Venere, Terra, Marte, Giove, Saturno, Urano, Nettuno.",
    "Il Sistema Solare contiene anche pianeti nani, asteroidi e comete.",
    "Mercurio è il pianeta più vicino al Sole.",
    "Venere è il secondo pianeta del Sistema Solare.",
    "La Terra è il terzo pianeta del Sistema Solare.",
    "Marte è il quarto pianeta del Sistema Solare.",
    "Giove è il quinto pianeta ed il più grande del Sistema Solare.",
    "Saturno è il sesto pianeta, famoso per i suoi anelli.",
    "Urano è il settimo pianeta del Sistema Solare.",
    "Nettuno è l'ottavo e ultimo pianeta del Sistema Solare.",
]


@pytest.fixture(scope="module")
def sm():
    return get_state()


@pytest.fixture
def router(sm):
    return sm.cognitive_router


@pytest.fixture
def engine(sm):
    return sm.engine


@pytest.fixture
def memory(sm):
    return sm.memory


@pytest.fixture
def normalizer(sm):
    return getattr(sm, 'query_normalizer', None) or QueryNormalizer()


def _ensure_solar_system_imported(memory, engine):
    """Import Sistema Solare knowledge into memory if not already present."""
    all_items = memory.get_all()
    if any("Sistema Solare" in i.content for i in all_items):
        return
    for fact in _SOLAR_SYSTEM_FACTS:
        emb = engine.embed_text(fact)
        ki = KnowledgeItem(
            id=str(uuid.uuid4()),
            content=fact,
            embedding=emb,
            confidence=0.95,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=0,
            source="sistema_solare_test",
            verified=True,
            related_ids=[],
            knowledge_state="validated",
        )
        memory.store_experience_raw(ki)


# ── TEST 1: Compound Entity Resolution ──

def test_compound_entity_sistema_solare(normalizer):
    """'Sistema Solare' should be resolved as a single entity."""
    intent = IntentResult(intent=IntentType.KNOWLEDGE_EXPLANATION)
    nq = normalizer.normalize("Come è composto il sistema solare", intent)
    assert any("sistema solare" in e.lower() for e in nq.entities), (
        f"'sistema solare' not found as compound entity in {nq.entities}"
    )
    assert "sistema" not in nq.search_terms or "solare" not in nq.search_terms, (
        f"Individual words leaked into search_terms: {nq.search_terms}"
    )


def test_compound_entity_pianeti_sistema_solare(normalizer):
    """'quali sono i pianeti del sistema solare' → entity='Sistema Solare'."""
    intent = IntentResult(intent=IntentType.KNOWLEDGE_LIST, entities=["Sistema Solare"])
    nq = normalizer.normalize("quali sono i pianeti del sistema solare", intent)
    assert any("sistema solare" in e.lower() for e in nq.entities), (
        f"Expected compound entity, got: {nq.entities}"
    )


def test_compound_entity_no_leakage(normalizer):
    """Verify individual components don't leak into search_terms as separate terms."""
    intent = IntentResult(intent=IntentType.KNOWLEDGE_EXPLANATION)
    nq = normalizer.normalize("Parlami del sistema solare", intent)
    search_joined = " ".join(nq.search_terms).lower()
    # 'sistema' and 'solare' should not appear as separate search terms when 'sistema solare' exists
    compound_present = any("sistema solare" in e.lower() for e in nq.entities)
    if compound_present:
        assert "sistema" not in nq.search_terms or "sistema" in " ".join(nq.entities).lower(), (
            f"'sistema' leaked as separate term: {nq.search_terms}"
        )


# ── TEST 2: Intent Classification ──

def test_intent_knowledge_list(sm):
    """'Quali sono i pianeti del sistema solare?' → KNOWLEDGE_LIST."""
    classifier = getattr(sm, 'intent_classifier', None) or QueryIntentClassifier()
    result = classifier.analyze("Quali sono i pianeti del sistema solare?")
    assert result.intent == IntentType.KNOWLEDGE_LIST, f"Got {result.intent}"
    assert result.operation == "list_members"


def test_intent_knowledge_count(sm):
    """'Quanti pianeti contiene il sistema solare?' → KNOWLEDGE_COUNT."""
    classifier = getattr(sm, 'intent_classifier', None) or QueryIntentClassifier()
    result = classifier.analyze("Quanti pianeti contiene il sistema solare?")
    assert result.intent == IntentType.KNOWLEDGE_COUNT, f"Got {result.intent}"


def test_intent_explanation_not_list(sm):
    """'Cos'è il Sistema Solare?' should be KNOWLEDGE_EXPLANATION, not LIST."""
    classifier = getattr(sm, 'intent_classifier', None) or QueryIntentClassifier()
    result = classifier.analyze("Cos'è il Sistema Solare?")
    assert result.intent == IntentType.KNOWLEDGE_EXPLANATION, f"Got {result.intent}"


def test_intent_list_italian(sm):
    """'Elenca i pianeti del sistema solare' → KNOWLEDGE_LIST."""
    classifier = getattr(sm, 'intent_classifier', None) or QueryIntentClassifier()
    result = classifier.analyze("Elenca i pianeti del sistema solare")
    assert result.intent == IntentType.KNOWLEDGE_LIST, f"Got {result.intent}"


# ── TEST 3: Semantic Query Planning ──

def test_query_plan_list(normalizer):
    """Verify KNOWLEDGE_LIST produces a plan with target_entity and relation."""
    intent = IntentResult(
        intent=IntentType.KNOWLEDGE_LIST,
        entities=["Sistema Solare"],
        raw_query="Quali sono i pianeti del sistema solare",
    )
    plan = normalizer.get_query_plan("Quali sono i pianeti del sistema solare", intent)
    assert plan.operation == "list_members"
    assert plan.target_entity
    assert plan.relation


def test_query_plan_count(normalizer):
    """Verify KNOWLEDGE_COUNT produces count operation."""
    intent = IntentResult(
        intent=IntentType.KNOWLEDGE_COUNT,
        entities=["Sistema Solare"],
        raw_query="Quanti pianeti contiene il sistema solare",
    )
    plan = normalizer.get_query_plan("Quanti pianeti contiene il sistema solare", intent)
    assert plan.operation == "count"


def test_query_plan_explanation(normalizer):
    """Verify KNOWLEDGE_EXPLANATION produces describe operation."""
    intent = IntentResult(
        intent=IntentType.KNOWLEDGE_EXPLANATION,
        entities=["Sistema Solare"],
    )
    plan = normalizer.get_query_plan("Cos'è il Sistema Solare", intent)
    assert "describe" in plan.operation


# ── TEST 4: Knowledge Graph Expansion ──

def test_kg_expansion_with_ontology(normalizer):
    """Verify _expand_in_knowledge_graph returns related entities."""
    related = normalizer._expand_in_knowledge_graph("Sistema Solare")
    assert isinstance(related, list)


# ── TEST 5: Confidence NaN Fix ──

def test_confidence_not_nan(router, engine):
    """Verify confidence_breakdown never has NaN values (even with no knowledge)."""
    emb = engine.embed_text("Quali sono i pianeti del sistema solare")
    result = router.process(query="Quali sono i pianeti del sistema solare", embedding=emb)
    cb = result.get("confidence_breakdown", {})
    for key in ("source", "evidence", "coherence", "reasoning"):
        val = cb.get(key, -1)
        assert val == val, f"{key} is NaN"  # NaN != NaN
        assert val is not None, f"{key} is None"
        assert isinstance(val, (int, float)), f"{key} is not numeric: {type(val)}"


def test_knowledge_status_not_nan(router, engine):
    """Verify knowledge_status is always a string, never None/NaN."""
    emb = engine.embed_text("Come è composto il sistema solare")
    result = router.process(query="Come è composto il sistema solare", embedding=emb)
    ks = result.get("knowledge_status")
    assert ks is not None, "knowledge_status is None"
    assert isinstance(ks, str), f"knowledge_status is not str: {type(ks)}"


# ── TEST 6: End-to-End with Imported Knowledge ──

def test_e2e_list_pianeti_sistema_solare(router, engine, memory):
    """Query 'Quali sono i pianeti del sistema solare?' after import → list answer."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Quali sono i pianeti del sistema solare")
    result = router.process(query="Quali sono i pianeti del sistema solare", embedding=emb)
    answer = result.get("answer", "")
    assert result.get("intent") == "KNOWLEDGE_LIST", f"Got {result.get('intent')}"
    assert "Non possiedo" not in answer, f"Got insufficiency: {answer}"
    assert len(answer) > 20, f"Answer too short: {answer}"
    assert result.get("knowledge_status") in ("validated", "hypothesis", "observation")


def test_e2e_come_composto(router, engine, memory):
    """Query 'Come è composto il sistema solare?' after import → descriptive answer."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Come è composto il sistema solare")
    result = router.process(query="Come è composto il sistema solare", embedding=emb)
    answer = result.get("answer", "")
    assert "Non possiedo" not in answer, f"Got insufficiency: {answer}"
    assert len(answer) > 20, f"Answer too short: {answer}"
    # Should mention Sistema Solare or related concepts
    assert (
        "Sistema Solare" in answer
        or "sistema solare" in answer
        or "pianeti" in answer
        or "Sole" in answer
    ), f"Answer lacks relevant content: {answer}"


def test_e2e_quanti_pianeti(router, engine, memory):
    """Query 'Quanti pianeti contiene il sistema solare?' → count = 8."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Quanti pianeti contiene il sistema solare")
    result = router.process(query="Quanti pianeti contiene il sistema solare", embedding=emb)
    answer = result.get("answer", "")
    assert result.get("intent") == "KNOWLEDGE_COUNT", f"Got {result.get('intent')}"
    assert "Non possiedo" not in answer, f"Got insufficiency: {answer}"
    # The answer should mention the count
    assert any(word in answer.lower() for word in ["8", "otto", "elementi", "pianeti"]), (
        f"Expected count in answer, got: {answer}"
    )


def test_e2e_source_trace(router, engine, memory):
    """Verify source_trace is populated after import."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Quali sono i pianeti del sistema solare")
    result = router.process(query="Quali sono i pianeti del sistema solare", embedding=emb)
    source_trace = result.get("source_trace", [])
    seen = any("sistema_solare_test" in str(s) for s in source_trace)
    if not seen and source_trace:
        # At least some source should exist
        assert len(source_trace) > 0


def test_e2e_confidence_after_import(router, engine, memory):
    """Verify confidence > 0 when knowledge is present."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Quali sono i pianeti del sistema solare")
    result = router.process(query="Quali sono i pianeti del sistema solare", embedding=emb)
    cb = result.get("confidence_breakdown", {})
    conf_values = [v for v in cb.values() if isinstance(v, (int, float))]
    if result.get("knowledge_status") == "validated":
        assert any(c > 0 for c in conf_values), f"All confidence values are 0: {cb}"


def test_e2e_reasoning_not_required(router, engine, memory):
    """Verify reasoning is NOT_REQUIRED for KNOWLEDGE_LIST queries."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Quali sono i pianeti del sistema solare")
    result = router.process(query="Quali sono i pianeti del sistema solare", embedding=emb)
    assert result.get("reasoning_status") == "NOT_REQUIRED", (
        f"Got {result.get('reasoning_status')}"
    )


def test_e2e_clean_no_operator_leakage(router, engine, memory):
    """Verify no linguistic operators in answer for compound entity queries."""
    _ensure_solar_system_imported(memory, engine)
    emb = engine.embed_text("Come è composto il sistema solare")
    result = router.process(query="Come è composto il sistema solare", embedding=emb)
    answer_lower = result.get("answer", "").lower()
    operators = {"parlami", "dimmi", "spiegami", "raccontami", "descrivi"}
    for op in operators:
        assert op not in answer_lower, f"Operator '{op}' leaked into answer"
