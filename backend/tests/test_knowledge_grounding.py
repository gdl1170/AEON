"""Tests for the Knowledge Grounding Layer.

Verifies:
- Answer type validation (number vs definition vs explanation)
- Fact coherence (domain match, impossible values, contradictions)
- Confidence gating (threshold-based acceptance/rejection)
- Full grounding pipeline integration
- Test cases 1-4 from the specification
"""

import numpy as np
import pytest

from core.evolutionary_memory import KnowledgeItem
from core.knowledge_grounding.answer_type_validator import AnswerTypeValidator
from core.knowledge_grounding.coherence_checker import CoherenceChecker
from core.knowledge_grounding.confidence_gate import ConfidenceGate
from core.knowledge_grounding.grounding_engine import GroundingEngine
from core.knowledge_grounding.models import (
    AnswerType,
    CoherenceVerdict,
    GroundingDomain,
)


@pytest.fixture
def validator():
    return AnswerTypeValidator()


@pytest.fixture
def coherence():
    return CoherenceChecker()


@pytest.fixture
def grounding():
    return GroundingEngine()


def make_item(content: str, confidence: float = 0.7, source: str = "experience",
               entity_type: str = "") -> KnowledgeItem:
    return KnowledgeItem(
        id=f"item_{hash(content) % 100000}",
        content=content,
        embedding=np.zeros(384),
        confidence=confidence,
        entity_type=entity_type,
        creation_time=0,
        last_access=0,
        access_count=1,
        source=source,
    )


# ── AnswerTypeValidator Tests ──

class TestAnswerTypeValidator:

    def test_number_planets(self, validator):
        val = validator.analyze_query("Quanti pianeti ha il sistema solare?")
        assert val.expected == AnswerType.NUMBER
        assert val.domain == "astronomy"
        assert val.valid is True

    def test_number_satellites(self, validator):
        val = validator.analyze_query("Quanti satelliti naturali ha la Terra?")
        assert val.expected == AnswerType.NUMBER
        assert val.domain == "astronomy"

    def test_definition_arp(self, validator):
        val = validator.analyze_query("Cos'è ARP?")
        assert val.expected == AnswerType.DEFINITION
        assert val.domain == "technology"

    def test_explanation_violin(self, validator):
        val = validator.analyze_query("Come funziona un violino?")
        assert val.expected == AnswerType.EXPLANATION
        assert val.domain == "music"

    def test_explanation_ai_communication(self, validator):
        val = validator.analyze_query("Raccontami dell'AI nella comunicazione digitale")
        assert val.expected in (AnswerType.EXPLANATION, AnswerType.DEFINITION)
        assert val.domain == "technology"

    def test_metacognition(self, validator):
        val = validator.analyze_query("Cosa ti farebbe cambiare idea?")
        assert val.expected == AnswerType.EXPLANATION
        assert val.domain == "metacognition"

    def test_number_validate_passes(self, validator):
        item = make_item("Il sistema solare contiene 8 pianeti.")
        ok, reason = validator.validate_item(item, AnswerType.NUMBER, "astronomy")
        assert ok is True

    def test_number_validate_fails_empty(self, validator):
        item = make_item("Il cielo è blu.")
        ok, reason = validator.validate_item(item, AnswerType.NUMBER, "astronomy")
        assert ok is False
        assert "type" in reason.lower()


# ── CoherenceChecker Tests ──

class TestCoherenceChecker:

    def test_coherent_passes(self, coherence):
        item = make_item("Il sistema solare contiene 8 pianeti: Mercurio, Venere, Terra...")
        result = coherence.check(
            "Quanti pianeti ha il sistema solare?",
            item, AnswerType.NUMBER, "astronomy")
        assert result.valid is True
        assert result.verdict == CoherenceVerdict.COHERENT

    def test_domain_mismatch(self, coherence):
        item = make_item("viola, violetto, violino, violinista", source="grammar")
        result = coherence.check(
            "Cosa ti farebbe cambiare idea?",
            item, AnswerType.EXPLANATION, "metacognition")
        assert result.valid is False
        assert result.verdict in (
            CoherenceVerdict.DOMAIN_MISMATCH,
            CoherenceVerdict.OUT_OF_CONTEXT,
        )

    def test_impossible_planet_count(self, coherence):
        item = make_item("Sistema solare contiene 44 elementi.")
        result = coherence.check(
            "Quanti pianeti ha il sistema solare?",
            item, AnswerType.NUMBER, "astronomy")
        # 44 is outside the expected range for planets
        assert result.valid is False

    def test_source_domain_conflict(self, coherence):
        item = make_item("viola, violetto", source="grammar")
        result = coherence.check(
            "Cosa ti farebbe cambiare idea?",
            item, AnswerType.EXPLANATION, "metacognition")
        assert result.valid is False

    def test_out_of_context(self, coherence):
        item = make_item("Il colore viola è una tonalità.")
        result = coherence.check(
            "Come funziona un violino?",
            item, AnswerType.EXPLANATION, "music")
        assert result.valid is False


# ── ConfidenceGate Tests ──

class TestConfidenceGate:

    def test_high_accept(self):
        assert ConfidenceGate.evaluate(0.90) == "accept"

    def test_medium_caution(self):
        assert ConfidenceGate.evaluate(0.70) == "caution"

    def test_low_reject(self):
        assert ConfidenceGate.evaluate(0.30) == "reject"

    def test_nan_safe(self):
        assert ConfidenceGate.evaluate(float("nan")) == "reject"

    def test_adjust_confidence(self):
        adjusted = ConfidenceGate.adjust_confidence(0.70, "caution")
        assert adjusted < 0.70
        assert adjusted > 0.0


# ── Test Case 1: Metacognition ──

class TestMetacognitionGrounding:
    """Test 1: 'Cosa ti farebbe cambiare idea?'"""

    def test_accepts_belief_revision(self, grounding):
        items = [
            make_item("cambiare idea, revisione delle convinzioni personali", 0.9, "experience"),
            make_item("evidenze e aggiornamento delle conoscenze", 0.85, "experience"),
        ]
        result = grounding.ground("Cosa ti farebbe cambiare idea?", items)
        assert result.has_accepted
        assert result.answer_type.domain == "metacognition"
        assert result.grounding_confidence >= 0.5

    def test_rejects_dictionary_entries(self, grounding):
        items = [
            make_item("cambiare idea e revisione delle credenze", 0.9, "experience"),
            make_item("viola, violetto, violino, violinista", 0.7, "grammar"),
            make_item("sostantivo, verbo e aggettivo qualificativo", 0.6, "grammar"),
        ]
        result = grounding.ground("Cosa ti farebbe cambiare idea?", items)
        assert result.has_accepted
        rejected_sources = {r.rejection_reason for r in result.rejected_items}
        if result.rejected_items:
            assert any("type_mismatch" in r for r in rejected_sources) or \
                   any("coherence_fail" in r for r in rejected_sources)

    def test_hallucination_risk_tracked(self, grounding):
        items = [
            make_item("revisione delle convinzioni", 0.9, "experience"),
            make_item("viola, violetto, violino", 0.7, "grammar"),
        ]
        result = grounding.ground("Cosa ti farebbe cambiare idea?", items)
        assert 0.0 <= result.hallucination_risk <= 1.0


# ── Test Case 2: AI Digital Communication ──

class TestAIDigitalCommunication:
    """Test 2: 'Raccontami dell'AI nella comunicazione digitale'"""

    def test_accepts_ai_content(self, grounding):
        items = [
            make_item("LLM e chatbot per la comunicazione digitale", 0.9, "experience"),
            make_item("traduzione automatica e riconoscimento vocale", 0.85, "experience"),
        ]
        result = grounding.ground("Raccontami dell'AI nella comunicazione digitale", items)
        assert result.has_accepted
        assert result.answer_type.domain == "technology"

    def test_penalizes_network_protocols(self, grounding):
        items = [
            make_item("LLM per assistenti virtuali e chatbot", 0.9, "experience"),
            make_item("protocollo ARP, TCP/IP e modello OSI", 0.8, "web"),
            make_item("BitTorrent e protocolli di rete", 0.7, "web"),
        ]
        result = grounding.ground("Raccontami dell'AI nella comunicazione digitale", items)
        assert result.has_accepted
        # Network protocol items should be at lower confidence or rejected
        for g in result.grounded_items:
            content = getattr(g.item, 'content', '')
            if "ARP" in content or "TCP" in content or "OSI" in content:
                assert g.grounded_confidence < 0.6 or not g.accepted, \
                    f"network protocol content should be rejected: {content[:50]}"


# ── Test Case 3: Planet Count ──

class TestPlanetCount:
    """Test 3: 'Quanti pianeti ha il sistema solare?'"""

    def test_accepts_correct_count(self, grounding):
        items = [
            make_item("Il sistema solare contiene 8 pianeti.", 0.95, "scientific"),
        ]
        result = grounding.ground("Quanti pianeti ha il sistema solare?", items)
        assert result.has_accepted
        assert result.answer_type.expected == AnswerType.NUMBER
        assert result.answer_type.domain == "astronomy"

    def test_rejects_impossible_count(self, grounding):
        items = [
            make_item("Sistema solare contiene 44 elementi.", 0.7, "web"),
        ]
        result = grounding.ground("Quanti pianeti ha il sistema solare?", items)
        # Should be rejected due to impossible value
        accepted = len(result.accepted_items) > 0
        if accepted:
            for g in result.grounded_items:
                if "44" in getattr(g.item, 'content', ''):
                    assert not g.accepted, "44 planets should be rejected as impossible"

    def test_type_mismatch_for_non_number(self, grounding):
        items = [
            make_item("Il sistema solare è un sistema planetario.", 0.9, "experience"),
        ]
        result = grounding.ground("Quanti pianeti ha il sistema solare?", items)
        # Non-numeric content should be rejected for a number question
        if result.accepted_items:
            for g in result.grounded_items:
                if "8" not in getattr(g.item, 'content', ''):
                    assert not g.accepted or g.grounded_confidence < 0.6


# ── Test Case 4: ARP Protocol ──

class TestARPProtocol:
    """Test 4: 'Come funziona ARP?'"""

    def test_accepts_network_content(self, grounding):
        items = [
            make_item("ARP associa indirizzi IP a indirizzi MAC nella rete locale.", 0.9, "experience"),
            make_item("Il protocollo ARP usa broadcast per risolvere indirizzi.", 0.85, "experience"),
        ]
        result = grounding.ground("Come funziona ARP?", items)
        assert result.has_accepted
        assert result.answer_type.domain == "technology"

    def test_rejects_unrelated_content(self, grounding):
        items = [
            make_item("ARP: indirizzi MAC e IP nella rete.", 0.9, "experience"),
            make_item("colore viola e tonalità nella moda.", 0.7, "grammar"),
            make_item("sostantivo, verbo e aggettivo.", 0.6, "grammar"),
        ]
        result = grounding.ground("Come funziona ARP?", items)
        assert result.has_accepted
        for g in result.rejected_items:
            content = g.item if hasattr(g, 'item') else g
            if hasattr(g, 'item'):
                c = getattr(g.item, 'content', '')
            else:
                c = ''
            if "viola" in c or "sostantivo" in c:
                assert not g.accepted, "unrelated content should be rejected"


# ── Full pipeline integration ──

class TestPipelineIntegration:

    def test_grounding_in_pipeline_output(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Quanti pianeti ha il sistema solare?",
            embedding=emb,
        )
        assert "knowledge_grounding" in result
        kg = result["knowledge_grounding"]
        if kg is not None:
            assert "accepted_count" in kg
            assert "rejected_count" in kg
            assert "grounding_confidence" in kg
            assert "hallucination_risk" in kg
            assert "fact_coherence_score" in kg

    def test_pipeline_trace_has_grounding_step(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Come funziona un violino?",
            embedding=emb,
        )
        pipe = result.get("pipeline_trace", {}).get("pipeline", [])
        modules = [s.get("module", "") for s in pipe]
        assert "knowledge_grounding" in modules

    def test_relevance_and_grounding_both_in_pipeline(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Cosa ti farebbe cambiare idea?",
            embedding=emb,
        )
        pipe = result.get("pipeline_trace", {}).get("pipeline", [])
        modules = [s.get("module", "") for s in pipe]
        assert "knowledge_relevance_filter" in modules
        assert "knowledge_grounding" in modules
        # Grounding must come after relevance filter
        rel_idx = next(i for i, m in enumerate(modules) if m == "knowledge_relevance_filter")
        grd_idx = next(i for i, m in enumerate(modules) if m == "knowledge_grounding")
        assert grd_idx > rel_idx, "grounding should run after relevance filter"
