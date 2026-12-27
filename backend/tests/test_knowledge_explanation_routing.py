"""Knowledge Explanation routing invariants (spec: separazione tra
conoscenza, reasoning ed evidence).

Invariants verified here:
  1. Knowledge Explanation answers come from the Knowledge Graph, with the
     Reasoning Engine NOT forced (reasoning_status == NOT_REQUIRED).
  2. Evidence is documentary/consolidated only: never ephemeral memory,
     hypotheses, patterns, curiosity or conversation items.
  3. Confidence is coherent with KG coverage; an explanation query with a
     populated concept yields confidence > the 0.15 ceiling used for
     memory-only queries.
  4. Reasoning runs only for inference-type intents (causal, comparison,
     deduction); its output is never dumped as a raw trace into the answer.
  5. Missing vs Unknown knowledge are distinguished: a resolved concept with
     no consolidated knowledge yields "Conosco il concetto X..." (not a
     generic unknown) and a certainty rationale.
  6. Curiosity questions are grounded on the active concept, never on
     generic conversational/episodic content.
  7. Response Validation does not block a query whose reasoning is not
     required.
  8. Regression: a query processed before an import never poisons a later
     query (EvolutionaryMemory retrieve cache invalidation).
"""
from __future__ import annotations

import time
import uuid

import numpy as np
import pytest

from core.evolutionary_memory import KnowledgeItem
from core.state_manager import get_state

_EPHEMERAL_SOURCES = {
    "memory_ephemeral", "ephemeral", "hypothesis", "pattern",
    "curiosity", "conversation", "conversazioni", "conversation_memory",
    "user_statement", "llm_answer", "web_cache", "cache", "context",
    "working_memory",
}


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


def _add_kg_concept(sm, subject: str, properties: list[str], source: str) -> None:
    """Create a validated concept node in the KG via the acquisition engine.

    `properties` are short noun-phrase objects (the relation validator
    rejects long free-text objects); source must be a high-reliability
    type so the candidate passes the validation threshold."""
    acq = sm.acquisition
    for prop in properties:
        cand = acq.submit_candidate(
            subject=subject,
            predicate="has_property",
            object=prop,
            source=source,
            context="test",
            extraction_confidence=0.9,
            evidence=[f"{source}:{prop[:40]}"],
            independent_sources=2,
        )
        if cand is not None:
            acq.validate_candidate(cand.id)


def _store_memory_item(memory, engine, content: str, source: str) -> None:
    ki = KnowledgeItem(
        id=str(uuid.uuid4()),
        content=content,
        embedding=engine.embed_text(content),
        confidence=0.95,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=0,
        source=source,
        verified=True,
        related_ids=[],
        knowledge_state="validated",
    )
    memory.store_experience_raw(ki)


# ── 1. Explanation from KG, no Reasoning forced ──

def test_explanation_from_kg_without_reasoning(sm, router, engine, memory):
    _add_kg_concept(
        sm, "python", ["linguaggio di programmazione"], "document",
    )
    emb = engine.embed_text("parlami di python")
    result = router.process(query="parlami di python", embedding=emb)
    answer = result.get("answer", "")
    assert "python" in answer.lower()
    assert "ReasoningTrace" not in answer
    assert result.get("reasoning_status") != "completed"
    assert result.get("intent") in ("KNOWLEDGE_EXPLANATION", "explanation_query")


# ── 2. Evidence only consolidated/documentary ──

def test_evidence_never_from_temporary_sources(sm, router, engine, memory):
    _store_memory_item(memory, engine,
                       "Python è un linguaggio di programmazione.",
                       "conversation")
    emb = engine.embed_text("parlami di python")
    result = router.process(query="parlami di python", embedding=emb)
    evidence = result.get("evidence") or []
    for e in evidence:
        assert str(e.get("source", "")).lower() not in _EPHEMERAL_SOURCES
        assert str(e.get("source_type", "")).lower() not in _EPHEMERAL_SOURCES


# ── 3. Confidence coherent with KG coverage ──

def test_explanation_confidence_reflects_kg_coverage(sm, router, engine, memory):
    _add_kg_concept(
        sm, "garbage collector", ["meccanismo software"], "document",
    )
    emb = engine.embed_text("parlami di garbage collector")
    result = router.process(query="parlami di garbage collector", embedding=emb)
    assert result.get("confidence", 0.0) > 0.15
    assert result.get("intent") in (
        "KNOWLEDGE_EXPLANATION", "explanation_query",
    )


# ── 4. Reasoning only for inference intents; never a trace dump ──

def test_causal_reasoning_does_not_dump_trace(sm, router, engine, memory):
    _add_kg_concept(
        sm, "python", ["linguaggio di programmazione"], "document",
    )
    emb = engine.embed_text("perché python usa il garbage collector")
    result = router.process(query="perché python usa il garbage collector", embedding=emb)
    answer = result.get("answer", "")
    assert "ReasoningTrace" not in answer
    assert str(result.get("reasoning_status")) in (
        "NOT_REQUIRED", "completed", "no_output", "None",
    )
    if result.get("reasoning_status") == "completed":
        assert len(answer) > 10


def test_explanation_query_never_activates_reasoning(sm, router, engine, memory):
    emb = engine.embed_text("parlami di crittografia quantistica")
    result = router.process(query="parlami di crittografia quantistica", embedding=emb)
    assert result.get("reasoning_status") in (
        "NOT_REQUIRED", "domain_knowledge", "self_knowledge",
    )


# ── 5. Missing vs Unknown distinguished + certainty rationale ──

def test_known_concept_without_knowledge_is_missing_not_unknown(
        sm, router, engine, memory):
    from core.cognitive_router import CognitiveRouter
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_acquisition_engine import authorized_write
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_node("Python", node_type="language",
                    embedding=np.zeros(384), confidence=0.99)
        kg.add_node("RMI", node_type="protocol",
                    embedding=np.zeros(384), confidence=0.99)
    standalone = CognitiveRouter(knowledge_graph=kg)
    result = standalone.process("rmi del python", np.zeros(384), mode="query")
    answer = result.get("answer", "").lower()
    assert result.get("resolved_concepts")
    assert "python" in answer or (result.get("unresolved_terms") or [])
    assert "conosco il concetto" in answer or "conoscenza consolidata" in answer


def test_certainty_rationale_present_when_coverage_without_sources(
        sm, router, engine, memory):
    _store_memory_item(
        memory, engine,
        "La crittografia quantistica è una tecnologia emergente.",
        "conversation",
    )
    emb = engine.embed_text("parlami di crittografia quantistica")
    result = router.process(
        query="parlami di crittografia quantistica", embedding=emb)
    assert result.get("certainty_rationale")


# ── 6. Curiosity grounded on the active concept ──

def test_curiosity_grounded_on_active_concept(sm, engine):
    emb = engine.embed_text("parlami di python")
    questions = sm.curiosity_engine.generate_internal_questions(
        emb, "parlami di python", max_questions=3, strict_sources=True,
    )
    assert questions
    joined = " ".join(questions).lower()
    assert "python" in joined


# ── 7. Validation does not block without reasoning ──

def test_validation_does_not_block_explanation_without_reasoning(
        sm, router, engine, memory):
    _add_kg_concept(
        sm, "python", ["linguaggio di programmazione"], "document",
    )
    emb = engine.embed_text("parlami di python")
    result = router.process(query="parlami di python", embedding=emb)
    assert result.get("answer")
    assert result.get("reasoning_status") != "completed"
    assert result.get("validated") is not False


# ── 8. Regression: import after a cold query never poisoned ──

def test_query_then_import_then_query_not_poisoned(sm, router, engine, memory):
    emb = engine.embed_text("come è composto il sistema solare")
    first = router.process(
        query="come è composto il sistema solare", embedding=emb)
    assert "non possiedo" in first.get("answer", "").lower()

    _store_memory_item(
        memory, engine,
        "Il Sistema Solare è composto dal Sole e da otto pianeti.",
        "routing_test_solar",
    )
    second = router.process(
        query="come è composto il sistema solare", embedding=emb)
    answer = second.get("answer", "").lower()
    assert "non possiedo" not in answer
    assert "sistema solare" in answer or "otto" in answer or "sole" in answer
