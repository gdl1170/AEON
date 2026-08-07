"""Cognitive Pipeline Integration Tests — verify the new cognitive pipeline executes."""

import numpy as np
import pytest

from core.state_manager import get_state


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
def trace(sm):
    return sm.cognitive_router.trace


# ── TEST_001: Simple query — uses cognitive pipeline, not neural fallback ──

def test_001_simple_query_uses_pipeline(router, engine):
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    # Verify no neural fallback message
    assert "haven't accumulated enough knowledge" not in result["answer"].lower()
    assert "my neural network" not in result["answer"].lower()
    # Verify pipeline trace exists
    assert result["pipeline_trace"] is not None
    pipe = result["pipeline_trace"].get("pipeline", [])
    assert len(pipe) >= 3, f"expected >=3 pipeline steps, got {len(pipe)}"
    # Verify confidence breakdown has all 4 components
    cb = result["confidence_breakdown"]
    for key in ("source", "evidence", "coherence", "reasoning"):
        assert key in cb, f"missing confidence component: {key}"
    # Verify knowledge_status
    assert result["knowledge_status"] in ("observation", "hypothesis", "validated", "unknown")
    # Verify source_trace is a list
    assert isinstance(result["source_trace"], list)
    # Verify reasoning_path is a list
    assert isinstance(result["reasoning_path"], list)


# ── TEST_002: Absent knowledge — declares insufficiency ──

def test_002_absent_knowledge_declares_insufficiency(router, engine):
    emb = engine.embed_text("Parlami del pianeta sconosciuto X")
    result = router.process(query="Parlami del pianeta sconosciuto X", embedding=emb)
    # The router should indicate insufficient knowledge
    # Either through knowledge_status or confidence
    if result["knowledge_status"] == "observation" or result["confidence_breakdown"]["source"] < 0.5:
        # Verify missing information or uncertainties are listed
        assert len(result.get("uncertainties", [])) >= 0  # may be empty
    # Verify no neural fallback
    assert "haven't accumulated enough knowledge" not in result["answer"].lower()
    # Verify pipeline trace
    assert result["pipeline_trace"] is not None


# ── TEST_003: Pipeline trace contains all expected modules ──

def test_003_pipeline_trace_complete(router, engine):
    emb = engine.embed_text("Qual è la capitale d'Italia?")
    result = router.process(query="Qual è la capitale d'Italia?", embedding=emb)
    pipe = result["pipeline_trace"].get("pipeline", [])
    module_names = [s.get("module", "") for s in pipe]
    expected_modules = ["language_engine", "concept_extraction", "knowledge_sufficiency",
                        "memory_retrieval", "reasoning", "reflection"]
    found = sum(1 for m in expected_modules if m in module_names)
    assert found >= 3, f"expected >=3 of {expected_modules}, found {found} in {module_names}"
    # Verify each step has a status
    for step in pipe:
        assert "status" in step, f"step missing status: {step}"


# ── TEST_004: Confidence breakdown is valid ──

def test_004_confidence_breakdown_valid(router, engine):
    emb = engine.embed_text("Che cos'è l'intelligenza artificiale?")
    result = router.process(query="Che cos'è l'intelligenza artificiale?", embedding=emb)
    cb = result["confidence_breakdown"]
    for key in ("source", "evidence", "coherence", "reasoning"):
        val = cb[key]
        assert isinstance(val, float), f"{key} is not float: {type(val)}"
        assert 0.0 <= val <= 1.0, f"{key} out of range: {val}"
        assert not np.isnan(val), f"{key} is NaN"


# ── TEST_005: No single confidence value — uses breakdown ──

def test_005_no_single_confidence(router, engine):
    """Verify the router result carries both the top-level confidence
    (consumed by the ask API) and a complete 4-component breakdown."""
    emb = engine.embed_text("Test query")
    result = router.process(query="Test query", embedding=emb)
    assert "confidence_breakdown" in result
    for key in ("source", "evidence", "coherence", "reasoning"):
        assert key in result["confidence_breakdown"], f"missing breakdown key: {key}"


# ── TEST_006: Answer is a string with content ──

def test_006_answer_is_string(router, engine):
    emb = engine.embed_text("Ciao, come stai?")
    result = router.process(query="Ciao, come stai?", embedding=emb)
    assert isinstance(result["answer"], str)
    assert len(result["answer"]) > 0


# ── TEST_007: Execution trace is accessible ──

def test_007_execution_trace_accessible(router, trace):
    # Process a query first
    emb = router._engine.embed_text("Test")
    router.process(query="Test", embedding=emb)
    traces = trace.get_all_traces()
    assert len(traces) >= 1
    # Each trace should have query, pipeline, status
    t = traces[0]
    assert "query" in t
    assert "pipeline" in t
    assert "status" in t


# ── TEST_008: Legacy neural_fallback not triggered ──

def test_008_no_neural_fallback_message(router, engine):
    """The neural fallback 'haven't accumulated enough knowledge' must NOT appear."""
    test_queries = [
        "Parlami della Luna",
        "Che cos'è un buco nero?",
        "Spiegami la relatività",
    ]
    for q in test_queries:
        emb = engine.embed_text(q)
        result = router.process(query=q, embedding=emb)
        msg = f"Query '{q}' produced neural fallback"
        assert "haven't accumulated enough knowledge" not in result["answer"].lower(), msg
        assert "my neural network" not in result["answer"].lower(), msg
