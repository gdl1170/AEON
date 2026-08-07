"""Query Normalization & Knowledge Alignment Tests.

Verifies that:
1. Conversational verbs are excluded from concepts
2. Entities are correctly extracted
3. Linguistic operators don't enter knowledge search
4. Insufficient answers don't include "parlami"
5. Reasoning is NOT_REQUIRED for descriptive intents
"""

import numpy as np
import pytest

from core.query_normalizer import QueryNormalizer
from core.state_manager import get_state
from models.query_intent import IntentResult, IntentType, NormalizedQuery


@pytest.fixture(scope="module")
def sm():
    return get_state()


@pytest.fixture
def normalizer(sm):
    n = getattr(sm, 'query_normalizer', None)
    if n is None:
        n = QueryNormalizer()
    return n


@pytest.fixture
def router(sm):
    return sm.cognitive_router


@pytest.fixture
def engine(sm):
    return sm.engine


# ── FASE 1+2: Query Normalization ──

def test_normalization_excludes_parlami(normalizer):
    """TEST 001: 'Parlami della Terra' → entities=['Terra'], no 'parlami'."""
    intent = IntentResult(intent=IntentType.KNOWLEDGE_EXPLANATION, entities=["Terra"])
    nq = normalizer.normalize("Parlami della Terra", intent)
    assert "parlami" in nq.excluded_terms, "parlami should be excluded"
    assert "parlami" not in nq.search_terms, "parlami must not be in search_terms"
    assert "Terra" in nq.entities, "Terra should be in entities"
    assert nq.operation == "DESCRIBE"
    assert nq.intent == "KNOWLEDGE_EXPLANATION"


def test_normalization_spiegami_perche(normalizer):
    """TEST 002: 'Spiegami perché la Terra orbita' → CAUSAL_REASONING, entities=['Terra','Sole']."""
    intent = IntentResult(
        intent=IntentType.CAUSAL_REASONING,
        entities=["Terra", "Sole"],
        requires_reasoning=True,
    )
    nq = normalizer.normalize("Spiegami perché la Terra orbita intorno al Sole", intent)
    assert "spiegami" in nq.excluded_terms
    assert "spiegami" not in nq.search_terms
    assert "Terra" in nq.entities
    assert "Sole" in nq.entities
    assert nq.intent == "CAUSAL_REASONING"


def test_normalization_raccontami_marte(normalizer):
    """TEST 003: 'Raccontami qualcosa su Marte' → entity='Marte', operation='DESCRIBE'."""
    intent = IntentResult(intent=IntentType.KNOWLEDGE_EXPLANATION, entities=["Marte"])
    nq = normalizer.normalize("Raccontami qualcosa su Marte", intent)
    assert "raccontami" in nq.excluded_terms
    assert "Marte" in nq.entities
    assert nq.operation == "DESCRIBE"


def test_normalization_confronta_terra_marte(normalizer):
    """TEST 004: 'Confronta Terra e Marte' → entities=['Terra','Marte'], intent=COMPARISON."""
    intent = IntentResult(
        intent=IntentType.COMPARISON,
        entities=["Terra", "Marte"],
        requires_reasoning=True,
    )
    nq = normalizer.normalize("Confronta Terra e Marte", intent)
    assert "confronta" in nq.excluded_terms or "Terra" in nq.entities
    assert "Terra" in nq.entities
    assert "Marte" in nq.entities
    assert nq.operation == "COMPARE"


def test_normalization_excluded_not_in_search(normalizer):
    """Verify excluded terms are never in search_terms."""
    intent = IntentResult(intent=IntentType.KNOWLEDGE_EXPLANATION, entities=["Terra"])
    nq = normalizer.normalize("Parlami della Terra per favore", intent)
    for excluded in nq.excluded_terms:
        assert excluded not in nq.search_terms, f"'{excluded}' leaked into search_terms"


# ── FASE 7: Response generator fix ──

def test_pipeline_no_parlami_in_answer(router, engine):
    """Verify 'Parlami della Terra' answer does not contain 'parlami'."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    answer = result.get("answer", "").lower()
    assert "parlami" not in answer, f"Answer should not contain 'parlami', got: {answer}"
    assert "haven't accumulated enough knowledge" not in answer


def test_pipeline_no_linguistic_operators_in_source_trace(router, engine):
    """Verify source_trace doesn't contain operator words."""
    emb = engine.embed_text("Raccontami qualcosa su Marte")
    result = router.process(query="Raccontami qualcosa su Marte", embedding=emb)
    source_trace = [s.lower() for s in result.get("source_trace", [])]
    operators = {"parlami", "dimmi", "spiegami", "raccontami", "descrivi"}
    for s in source_trace:
        for op in operators:
            assert op not in s, f"Operator '{op}' leaked into source_trace: {s}"


# ── FASE 8: Reasoning trace fix ──

def test_reasoning_not_required_for_knowledge_explanation(router, engine):
    """Verify reasoning is NOT_REQUIRED for descriptive queries."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    assert result.get("reasoning_status") == "NOT_REQUIRED", (
        f"Expected NOT_REQUIRED, got {result.get('reasoning_status')}"
    )


def test_reasoning_not_required_for_fact_lookup(router, engine):
    """Verify reasoning is NOT_REQUIRED for fact lookup."""
    emb = engine.embed_text("Qual è la distanza tra Terra e Luna")
    result = router.process(query="Qual è la distanza tra Terra e Luna", embedding=emb)
    assert result.get("reasoning_status") == "NOT_REQUIRED"


def test_reasoning_not_nan(router, engine):
    """Verify reasoning confidence is never NaN."""
    emb = engine.embed_text("Parlami della Luna")
    result = router.process(query="Parlami della Luna", embedding=emb)
    breakdown = result.get("confidence_breakdown", {})
    for key, val in breakdown.items():
        assert val == val, f"{key} is NaN"  # NaN != NaN
        assert val is not None, f"{key} is None"


# ── FASE 5+6: Knowledge Sufficiency with normalized query ──

def test_sufficiency_with_normalized_query(sm, normalizer):
    """Verify KnowledgeSufficiencyEngine works with NormalizedQuery."""
    sufficiency = sm.sufficiency_engine
    emb = np.zeros(64, dtype=np.float32)
    intent = IntentResult(intent=IntentType.KNOWLEDGE_EXPLANATION, entities=["Terra"])
    nq = normalizer.normalize("Parlami della Terra", intent)
    result = sufficiency.evaluate(
        query="Parlami della Terra",
        embedding=emb,
        normalized_query=nq,
    )
    assert "knowledge_available" in result
    missing = result.get("missing_information", [])
    assert "parlami" not in missing, f"'parlami' should not be in missing_information: {missing}"


def test_insufficient_answer_clean(router, engine):
    """Verify insufficient answer uses entities, not raw operators."""
    emb = engine.embed_text("Parlami della Terra")
    result = router.process(query="Parlami della Terra", embedding=emb)
    answer = result.get("answer", "")
    assert "parlami" not in answer.lower(), f"Got: {answer}"
    if "Non possiedo" in answer:
        assert "Terra" in answer, f"Expected 'Terra' in answer, got: {answer}"
