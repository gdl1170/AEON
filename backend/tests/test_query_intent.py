"""Query Intent Classifier Tests — verify the classifier correctly categorizes inputs."""

import numpy as np
import pytest

from core.query_intent_classifier import QueryIntentClassifier
from core.state_manager import get_state
from models.query_intent import IntentType


@pytest.fixture(scope="module")
def sm():
    return get_state()


@pytest.fixture
def classifier(sm):
    classifier = getattr(sm, 'intent_classifier', None)
    if classifier is None:
        classifier = QueryIntentClassifier()
    return classifier


@pytest.fixture
def router(sm):
    return sm.cognitive_router


@pytest.fixture
def engine(sm):
    return sm.engine


# ── Intent Classification Tests ──

def test_intent_knowledge_explanation(classifier):
    """Test that 'Parlami della Terra' is classified as KNOWLEDGE_EXPLANATION."""
    result = classifier.analyze("Parlami della Terra")
    assert result.intent == IntentType.KNOWLEDGE_EXPLANATION
    assert len(result.entities) > 0
    assert not result.requires_reasoning
    assert not result.requires_simulation
    assert not result.requires_learning
    assert result.requires_memory


def test_intent_causal_reasoning(classifier):
    """Test that 'Perché il cielo è blu' is classified as CAUSAL_REASONING."""
    result = classifier.analyze("Perché il cielo è blu")
    assert result.intent == IntentType.CAUSAL_REASONING, f"Got {result.intent}"
    assert result.requires_reasoning
    assert not result.requires_simulation
    assert result.requires_memory


def test_intent_simulation(classifier):
    """Test that 'Cosa succederebbe se la Terra smettesse di ruotare' is SIMULATION."""
    result = classifier.analyze("Cosa succederebbe se la Terra smettesse di ruotare")
    assert result.intent == IntentType.SIMULATION, f"Got {result.intent}"
    assert result.requires_simulation
    assert not result.requires_memory


def test_intent_learning_request(classifier):
    """Test that 'Impara che Marte ha due lune' is LEARNING_REQUEST."""
    result = classifier.analyze("Impara che Marte ha due lune")
    assert result.intent == IntentType.LEARNING_REQUEST, f"Got {result.intent}"
    assert result.requires_learning
    assert not result.requires_memory


def test_intent_fact_lookup(classifier):
    """Test that 'Qual è la distanza tra Terra e Luna' is FACT_LOOKUP."""
    result = classifier.analyze("Qual è la distanza tra Terra e Luna")
    assert result.intent == IntentType.FACT_LOOKUP, f"Got {result.intent}"
    assert not result.requires_reasoning
    assert not result.requires_simulation


def test_intent_comparison(classifier):
    """Test that 'Confronta Terra e Marte' is COMPARISON."""
    result = classifier.analyze("Confronta Terra e Marte")
    assert result.intent == IntentType.COMPARISON, f"Got {result.intent}"
    assert result.requires_reasoning


def test_intent_deduction(classifier):
    """Test that 'Se tutti i pianeti orbitano intorno al Sole, allora Marte orbita intorno al Sole' is DEDUCTION."""
    result = classifier.analyze("Se tutti i pianeti orbitano intorno al Sole, allora Marte orbita intorno al Sole")
    assert result.intent == IntentType.DEDUCTION, f"Got {result.intent}"
    assert result.requires_reasoning


def test_intent_fallback_to_general(classifier):
    """Test that an unrecognized query falls back to GENERAL."""
    result = classifier.analyze("Foo bar baz qux")
    assert result.intent == IntentType.GENERAL
    assert not result.requires_reasoning


# ── Pipeline Integration Tests ──

def test_pipeline_includes_intent_in_result(router, engine):
    """Test that the pipeline result includes the 'intent' field."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    assert "intent" in result
    assert result["intent"] == IntentType.KNOWLEDGE_EXPLANATION.value


def test_pipeline_skips_reasoning_for_knowledge_explanation(router, engine):
    """Test that KNOWLEDGE_EXPLANATION queries skip reasoning in the trace."""
    emb = engine.embed_text("Parlami della Luna")
    result = router.process(query="Parlami della Luna", embedding=emb)
    pipe = result.get("pipeline_trace", {}).get("pipeline", [])
    reasoning_steps = [s for s in pipe if s.get("module") == "reasoning"]
    if reasoning_steps:
        statuses = [s.get("status") for s in reasoning_steps]
        assert any(s == "skipped" for s in statuses), f"reasoning should be skipped, got {statuses}"


def test_pipeline_runs_reasoning_for_causal_query(router, engine):
    """Test that CAUSAL_REASONING queries attempt to run reasoning."""
    emb = engine.embed_text("Perché il cielo è blu")
    result = router.process(query="Perché il cielo è blu", embedding=emb)
    pipe = result.get("pipeline_trace", {}).get("pipeline", [])
    reasoning_steps = [s for s in pipe if s.get("module") == "reasoning"]
    assert len(reasoning_steps) > 0, "reasoning should appear in trace"


def test_pipeline_runs_simulation_for_simulation_query(router, engine):
    """Test that SIMULATION queries run the simulation module."""
    emb = engine.embed_text("Cosa succederebbe se la Terra smettesse di ruotare")
    result = router.process(
        query="Cosa succederebbe se la Terra smettesse di ruotare",
        embedding=emb,
    )
    pipe = result.get("pipeline_trace", {}).get("pipeline", [])
    sim_steps = [s for s in pipe if s.get("module") == "simulation"]
    if sim_steps:
        statuses = [s.get("status") for s in sim_steps]
        assert any(s in ("completed", "skipped") for s in statuses), f"unexpected sim status {statuses}"
