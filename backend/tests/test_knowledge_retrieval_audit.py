"""Knowledge Retrieval Audit — End-to-End test.

Verifies the full knowledge flow:
import → KnowledgeItem → consolidation → memory → KG → retrieval → answer
"""

import json
import os
import time
from pathlib import Path

import numpy as np
import pytest

from core.state_manager import get_state
from models.query_intent import IntentResult, IntentType


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_DATASET = DATA_DIR / "terra_knowledge_test.json"


def _ensure_terra_imported(memory, engine):
    """Import Terra knowledge into memory if not already present."""
    all_items = memory.get_all()
    if any(i.source == "terra_test_dataset" for i in all_items):
        return
    data = load_test_data()
    for fact in data["facts"]:
        emb = engine.embed_text(fact)
        from core.evolutionary_memory import KnowledgeItem
        import uuid
        ki = KnowledgeItem(
            id=str(uuid.uuid4()),
            content=fact,
            embedding=emb,
            confidence=0.95,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=0,
            source=data["source"],
            verified=True,
            related_ids=[],
            knowledge_state="validated",
        )
        memory.store_experience_raw(ki)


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
def kg(sm):
    return sm.knowledge_graph


@pytest.fixture
def ontology(sm):
    return sm.ontology


def load_test_data():
    """Load the Terra knowledge test dataset."""
    with open(TEST_DATASET, "r", encoding="utf-8") as f:
        return json.load(f)


# ── FASE 1: Knowledge Retrieval Trace ──

def test_retrieval_trace_exists(router):
    """Verify the CognitiveRouter has a retrieval_trace."""
    assert hasattr(router, "retrieval_trace")
    assert router.retrieval_trace is not None


def test_retrieval_trace_records_steps(router, engine):
    """Verify a query produces retrieval steps in the trace."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    audit = result.get("audit", {})
    assert audit, "Expected audit info in result"
    trace_id = audit.get("trace_id", "")
    assert trace_id, "Expected audit trace_id"
    trace = router.retrieval_trace.get_trace(trace_id)
    assert trace is not None, "Expected retrieval trace to exist"
    steps = trace.get("retrieval_steps", [])
    assert len(steps) >= 3, f"Expected >=3 retrieval steps, got {len(steps)}"


# ── FASE 2: Query Normalization Audit ──

def test_normalization_audit_entities_only(router, engine):
    """Verify that 'Parlami della Terra' propagates only 'Terra' to later modules."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    assert "Parlami" not in result.get("entities", []), (
        f"'Parlami' leaked into entities: {result.get('entities')}"
    )
    assert "Terra" in result.get("entities", [])
    related = result.get("related_concepts", [])
    operator_words = {"parlami", "dimmi", "spiegami", "raccontami", "descrivi"}
    for op in operator_words:
        assert op not in [c.lower() for c in related], f"Operator '{op}' leaked into related_concepts"


# ── FASE 3-4-5-6-7: Knowledge Sufficiency & Memory Audit ──

def test_sufficiency_audit_output(router, engine):
    """Verify sufficiency engine produces detailed audit fields."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    audit_result = result.get("audit", {})
    diagnosis = audit_result.get("diagnosis", {})
    assert "total_steps" in diagnosis
    assert "failed_steps" in diagnosis
    assert "missing_entities" in diagnosis


def test_failure_point_detection(router, engine):
    """Verify failure diagnosis detects where knowledge is missing."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    diagnosis = result.get("audit", {}).get("diagnosis", {})
    # If knowledge is absent, we expect one or more failed retrieval modules
    if not result.get("knowledge_status") == "validated":
        failed = diagnosis.get("failed_steps", [])
        if failed:
            known_modules = {
                "knowledge_sufficiency", "memory_retrieval", "knowledge_graph",
                "reasoning", "simulation",
            }
            for f in failed:
                assert f.get("module", "") in known_modules, (
                    f"Unexpected failed module: {f.get('module')}"
                )


# ── FASE 8: Source Traceability ──

def test_source_trace_in_result(router, engine):
    """Verify source_trace is always present."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    assert "source_trace" in result


# ── FASE 9: Failure Point Classification ──

def test_diagnosis_categories(router, engine):
    """Verify diagnosis returns all expected fields."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    diagnosis = result.get("audit", {}).get("diagnosis", {})
    assert "query" in diagnosis
    assert "total_steps" in diagnosis
    assert "last_successful_module" in diagnosis
    assert "first_failed_module" in diagnosis


# ── FASE 10: End-to-End Terra Knowledge ──

def test_terra_dataset_exists():
    """Verify the test dataset file exists."""
    assert TEST_DATASET.exists(), f"Missing test dataset: {TEST_DATASET}"
    data = load_test_data()
    assert data["concept"] == "Terra"
    assert len(data["facts"]) >= 3


def test_import_terra_knowledge(memory, sm):
    """Import Terra facts into memory and verify they're stored."""
    data = load_test_data()
    engine = sm.engine
    imported_ids = []
    for fact in data["facts"]:
        emb = engine.embed_text(fact)
        from core.evolutionary_memory import KnowledgeItem
        import uuid
        ki = KnowledgeItem(
            id=str(uuid.uuid4()),
            content=fact,
            embedding=emb,
            confidence=0.95,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=0,
            source=data["source"],
            verified=True,
            related_ids=[],
            knowledge_state="validated",
        )
        memory.store_experience_raw(ki)
        imported_ids.append(ki.id)

    # Verify items are stored
    all_items = memory.get_all()
    stored_facts = [i for i in all_items if i.source == data["source"]]
    assert len(stored_facts) >= len(data["facts"]), (
        f"Expected {len(data['facts'])} facts, got {len(stored_facts)}"
    )


def test_search_terra_in_memory(memory):
    """Verify Terra items can be found by label search."""
    all_items = memory.get_all()
    terra_items = [i for i in all_items if "Terra" in i.content]
    assert len(terra_items) > 0, "No Terra items found in memory after import"

    # Test search_by_label
    if hasattr(memory, 'search_by_label'):
        found = memory.search_by_label("Terra")
        assert len(found) > 0, "search_by_label returned no results for Terra"


def test_audit_terra_in_memory(memory):
    """Verify audit_knowledge finds Terra items."""
    all_items = memory.get_all()
    terra_items = [i for i in all_items if "Terra" in i.content]
    if terra_items:
        max_conf = max(i.confidence for i in terra_items)
        states = {i.knowledge_state for i in terra_items}
        assert max_conf > 0, "Terra items have zero confidence"
        # At least one should be validated or hypothesis
        assert "validated" in states or "hypothesis" in states or "observation" in states


def test_query_terra_after_import(router, engine, memory):
    """Query 'Parlami della Terra' after importing knowledge.

    Should return knowledge about Terra, not an insufficiency message.
    """
    _ensure_terra_imported(memory, engine)
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    answer = result.get("answer", "")
    assert "Non possiedo" not in answer, (
        f"Should have knowledge after import, got: {answer}"
    )
    # Should contain relevant content
    assert "Terra" in answer or "pianeta" in answer or "Sistema Solare" in answer, (
        f"Answer lacks Terra knowledge: {answer}"
    )
    assert result.get("intent") == "KNOWLEDGE_EXPLANATION"
    assert result.get("reasoning_status") == "NOT_REQUIRED"
    assert result.get("knowledge_status") in ("validated", "hypothesis", "observation")


def test_source_trace_after_import(router, engine, memory):
    """Verify source_trace includes the test dataset source after import."""
    # Import Terra knowledge (idempotent)
    _ensure_terra_imported(memory, engine)
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    source_trace = result.get("source_trace", [])
    if source_trace:
        seen = any("terra_test_dataset" in str(s) for s in source_trace)
        assert seen, f"Expected terra_test_dataset in source_trace, got: {source_trace}"



def test_related_concepts_after_import(router, engine, memory):
    """Verify related concepts include Solare, Luna, Sole after import."""
    _ensure_terra_imported(memory, engine)
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    related = " ".join(result.get("related_concepts", []))
    assert "Terra" in related or "Sole" in related or "Solare" in related, (
        f"Expected related concepts about Terra, got: {result.get('related_concepts')}"
    )


def test_confidence_breakdown_valid(router, engine, memory):
    """Verify confidence_breakdown has valid (non-NaN) values."""
    _ensure_terra_imported(memory, engine)
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    cb = result.get("confidence_breakdown", {})
    for key in ("source", "evidence", "coherence", "reasoning"):
        assert key in cb, f"Missing {key} in confidence_breakdown"
        val = cb[key]
        assert val == val, f"{key} is NaN"
        assert 0.0 <= val <= 1.0, f"{key}={val} out of range [0,1]"


def test_knowledge_flow_full_cycle(sm, router, engine, memory):
    """Full end-to-end: import → store → retrieve → answer with complete audit."""
    # 1. Load and import knowledge (idempotent)
    _ensure_terra_imported(memory, engine)

    # 2. Verify memory
    all_items = memory.get_all()
    terra_items = [i for i in all_items if "Terra" in i.content]
    assert len(terra_items) > 0, "No Terra items stored"

    # 3. Query
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)

    # 4. Verify complete answer
    answer = result.get("answer", "")
    assert "Non possiedo" not in answer, (
        f"Full cycle failed: still insufficient after import: {answer}"
    )
    assert len(answer) > 20, f"Answer too short: {answer}"

    # 5. Verify audit trace
    audit = result.get("audit", {})
    assert audit.get("trace_id", ""), "Missing audit trace_id"
    diagnosis = audit.get("diagnosis", {})
    assert diagnosis.get("total_steps", 0) > 0, "No retrieval steps"

    # 6. Verify knowledge status
    assert result.get("knowledge_status") is not None
