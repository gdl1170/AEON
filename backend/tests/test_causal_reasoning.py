"""Tests for the Causal Reasoning Engine.

Verifies:
- Domain alignment for earth science, physics, technology
- Causal graph construction from text
- Causal inference (cause → mechanism → effect chains)
- Causal validation (domain, completeness, contradictions)
- Full orchestrated pipeline via CausalEngine
- Integration with CognitiveRouter
"""

import numpy as np
import pytest

from core.evolutionary_memory import KnowledgeItem
from core.causal_reasoning.causal_engine import CausalEngine
from core.causal_reasoning.causal_graph import CausalGraphBuilder
from core.causal_reasoning.causal_inference import CausalInferenceEngine
from core.causal_reasoning.causal_validator import CausalValidator
from core.causal_reasoning.domain_alignment import DomainAlignmentEngine
from core.causal_reasoning.models import (
    CausalDomain,
    CausalRelation,
    CausalVerification,
)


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


@pytest.fixture
def aligner():
    return DomainAlignmentEngine()


@pytest.fixture
def graph_builder():
    return CausalGraphBuilder()


@pytest.fixture
def inference():
    return CausalInferenceEngine()


@pytest.fixture
def validator():
    return CausalValidator()


@pytest.fixture
def engine():
    return CausalEngine()


# ── Domain Alignment Tests ──

class TestDomainAlignment:

    def test_earthquake_domain(self, aligner):
        result = aligner.align_domain("Cosa causa i terremoti?")
        assert result.domain == CausalDomain.EARTH_SCIENCE.value
        assert result.confidence >= 0.5
        assert result.concepts

    def test_ice_floating_domain(self, aligner):
        result = aligner.align_domain("Perché il ghiaccio galleggia sull'acqua?")
        assert result.domain == CausalDomain.PHYSICS.value
        assert result.confidence >= 0.5

    def test_sky_blue_domain(self, aligner):
        result = aligner.align_domain("Perché il cielo è blu?")
        assert result.domain == CausalDomain.PHYSICS.value
        assert result.confidence >= 0.5

    def test_wifi_slowdown_domain(self, aligner):
        result = aligner.align_domain("Perché una rete WiFi rallenta quando aumenta il numero di utenti?")
        assert result.domain == CausalDomain.TECHNOLOGY.value
        assert result.confidence >= 0.5

    def test_unknown_domain(self, aligner):
        result = aligner.align_domain("Qual è il tuo colore preferito?")
        assert result.domain == CausalDomain.UNKNOWN.value
        assert result.confidence == 0.0


# ── Causal Graph Builder Tests ──

class TestCausalGraphBuilder:

    def test_extract_causal_from_text(self, graph_builder):
        items = [
            make_item("Il movimento delle placche tettoniche causa i terremoti.", 0.9, "experience"),
        ]
        graph = graph_builder.build_causal_graph(items, domain="earth_science")
        assert len(graph.edges) > 0
        rel = graph.edges[0]
        assert rel.cause
        assert rel.effect
        assert rel.mechanism

    def test_extract_arrow_syntax(self, graph_builder):
        items = [
            make_item("placche → stress → rottura → terremoto", 0.8, "experience"),
        ]
        graph = graph_builder.build_causal_graph(items, domain="earth_science")
        assert len(graph.edges) > 0

    def test_multiple_sentences(self, graph_builder):
        items = [
            make_item("La luce solare attraversa l'atmosfera. Questo produce scattering Rayleigh.", 0.85, "experience"),
        ]
        graph = graph_builder.build_causal_graph(items, domain="physics")
        assert len(graph.edges) >= 1

    def test_no_causal_content(self, graph_builder):
        items = [
            make_item("Il cielo è blu.", 0.5, "experience"),
        ]
        graph = graph_builder.build_causal_graph(items, domain="physics")
        assert len(graph.edges) == 0


# ── Causal Inference Tests ──

class TestCausalInference:

    def test_earthquake_chain(self, inference):
        trace = inference.infer_cause(
            effect="Terremoto",
            domain="earth_science",
            query="Cosa causa i terremoti?",
        )
        assert trace.status == "causal_chain_complete"
        assert trace.conclusion is not None
        assert len(trace.causal_chain) >= 3
        assert trace.confidence >= 0.5

    def test_earthquake_chain_has_expected_steps(self, inference):
        trace = inference.infer_cause(
            effect="Terremoto",
            domain="earth_science",
            query="Cosa causa i terremoti?",
        )
        chain_text = " ".join(trace.causal_chain).lower()
        assert "placche" in chain_text or "tettonica" in chain_text
        assert "faglia" in chain_text or "stress" in chain_text or "energia" in chain_text

    def test_ice_floating(self, inference):
        trace = inference.infer_cause(
            effect="Galleggiamento del ghiaccio sull'acqua",
            domain="physics",
            query="Perché il ghiaccio galleggia sull'acqua?",
        )
        assert trace.status == "causal_chain_complete"
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert "densità" in chain_text or "ghiaccio" in chain_text

    def test_sky_blue(self, inference):
        trace = inference.infer_cause(
            effect="Colore blu del cielo",
            domain="physics",
            query="Perché il cielo è blu?",
        )
        assert trace.status == "causal_chain_complete"
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert "scattering" in chain_text or "blu" in chain_text

    def test_wifi_slowdown(self, inference):
        trace = inference.infer_cause(
            effect="Rallentamento della rete WiFi",
            domain="technology",
            query="Perché una rete WiFi rallenta quando aumenta il numero di utenti?",
        )
        assert trace.status == "causal_chain_complete"
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert "contesa" in chain_text or "collision" in chain_text or "banda" in chain_text

    def test_unknown_effect(self, inference):
        trace = inference.infer_cause(
            effect="Colore preferito",
            domain="general",
            query="Cosa causa il colore preferito?",
        )
        assert trace.status == "insufficient_causal_evidence"


# ── Causal Validator Tests ──

class TestCausalValidator:

    def test_validates_complete_chain(self, validator, inference):
        trace = inference.infer_cause(
            effect="Terremoto", domain="earth_science",
            query="Cosa causa i terremoti?",
        )
        validated = validator.validate_chain(trace)
        assert validated.verification == CausalVerification.CONFIRMED

    def test_domain_mismatch_rejected(self, validator):
        from core.causal_reasoning.models import CausalReasoningTrace
        trace = CausalReasoningTrace(
            query="Cosa causa i terremoti?",
            domain="technology",
            causal_chain=["Rete → Collisione"],
            conclusion="test",
            confidence=0.8,
        )
        from core.causal_reasoning.models import DomainResult
        domain_result = DomainResult(domain="earth_science", confidence=0.9)
        validated = validator.validate_chain(trace, domain_result=domain_result)
        assert validated.verification == CausalVerification.INSUFFICIENT

    def test_shallow_chain_rejected(self, validator):
        from core.causal_reasoning.models import CausalReasoningTrace
        trace = CausalReasoningTrace(
            query="Cosa causa X?",
            domain="general",
            causal_chain=["A"],
            conclusion="B",
            confidence=0.8,
        )
        validated = validator.validate_chain(trace)
        assert validated.verification == CausalVerification.SPECULATIVE

    def test_low_confidence_speculative(self, validator):
        from core.causal_reasoning.models import CausalReasoningTrace
        trace = CausalReasoningTrace(
            query="Cosa causa X?",
            domain="general",
            causal_chain=["A → B", "B → C"],
            conclusion="B è causato da A",
            confidence=0.15,
        )
        validated = validator.validate_chain(trace)
        assert validated.verification == CausalVerification.SPECULATIVE


# ── Test Case 1: Earthquakes ──

class TestEarthquakeCausalChain:
    """Test 1: 'Cosa causa i terremoti?'"""

    def test_full_pipeline(self, engine):
        trace = engine.reason("Cosa causa i terremoti?")
        assert trace.status == "causal_chain_complete"
        assert trace.conclusion is not None
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert any(kw in chain_text for kw in
                   ["placche", "tettonica", "faglia", "stress", "energia", "sismica"])

    def test_chain_contains_mechanism(self, engine):
        trace = engine.reason("Cosa causa i terremoti?")
        chain_text = " ".join(trace.causal_chain).lower()
        assert any(kw in chain_text for kw in
                   ["accumulo", "rilascio", "rottura", "propagazione"])

    def test_detects_domain_correctly(self, engine):
        trace = engine.reason("Cosa causa i terremoti?")
        assert trace.domain == "earth_science"

    def test_rejects_wrong_domain_knowledge(self, engine):
        items = [
            make_item("protocolli broadcast, collisioni, ALOHA, Ethernet", 0.9, "web"),
        ]
        trace = engine.reason("Cosa causa i terremoti?", knowledge_items=items)
        # Should still find the built-in causal chain (domain-aligned)
        assert trace.status == "causal_chain_complete"


# ── Test Case 2: Ice Floating ──

class TestIceFloating:
    """Test 2: 'Perché il ghiaccio galleggia sull'acqua?'"""

    def test_full_pipeline(self, engine):
        trace = engine.reason("Perché il ghiaccio galleggia sull'acqua?")
        assert trace.status == "causal_chain_complete"
        assert trace.conclusion is not None
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert "densità" in chain_text or "ghiaccio" in chain_text

    def test_domain_physics(self, engine):
        trace = engine.reason("Perché il ghiaccio galleggia sull'acqua?")
        assert trace.domain == "physics"


# ── Test Case 3: Sky Blue ──

class TestSkyBlue:
    """Test 3: 'Perché il cielo è blu?'"""

    def test_full_pipeline(self, engine):
        trace = engine.reason("Perché il cielo è blu?")
        assert trace.status == "causal_chain_complete"
        assert trace.conclusion is not None
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert any(kw in chain_text for kw in
                   ["scattering", "luce", "blu", "raggi"])

    def test_domain_physics(self, engine):
        trace = engine.reason("Perché il cielo è blu?")
        assert trace.domain == "physics"


# ── Test Case 4: WiFi Slowdown ──

class TestWiFiSlowdown:
    """Test 4: 'Perché una rete WiFi rallenta quando aumenta il numero di utenti?'"""

    def test_full_pipeline(self, engine):
        trace = engine.reason(
            "Perché una rete WiFi rallenta quando aumenta il numero di utenti?")
        assert trace.status == "causal_chain_complete"
        assert trace.conclusion is not None
        assert trace.confidence >= 0.5
        chain_text = " ".join(trace.causal_chain).lower()
        assert any(kw in chain_text for kw in
                   ["contesa", "collision", "banda", "utenti", "canale"])

    def test_domain_technology(self, engine):
        trace = engine.reason(
            "Perché una rete WiFi rallenta quando aumenta il numero di utenti?")
        assert trace.domain == "technology"


# ── Insufficient Evidence Tests ──

class TestInsufficientEvidence:

    def test_unknown_effect(self, engine):
        trace = engine.reason("Cosa causa il colore preferito di qualcuno?")
        assert trace.status == "insufficient_causal_evidence"

    def test_general_query(self, engine):
        trace = engine.reason("Qual è il tuo nome?")
        assert trace.status == "insufficient_causal_evidence"

    def test_no_hallucination(self, engine):
        trace = engine.reason("Cosa causa l'esistenza degli unicorni?")
        assert trace.status == "insufficient_causal_evidence"
        assert trace.conclusion is None


# ── CausalEngine.is_causal_query Tests ──

class TestIsCausalQuery:

    def test_causal_italian(self):
        assert CausalEngine.is_causal_query("Cosa causa i terremoti?") is True

    def test_causal_english(self):
        assert CausalEngine.is_causal_query("What causes earthquakes?") is True

    def test_causal_why(self):
        assert CausalEngine.is_causal_query("Perché il cielo è blu?") is True

    def test_non_causal(self):
        assert CausalEngine.is_causal_query("Qual è la capitale d'Italia?") is False

    def test_causal_mechanism(self):
        assert CausalEngine.is_causal_query("Qual è il meccanismo dietro i terremoti?") is True


# ── Causal Explanation Tests ──

class TestCausalExplanation:

    def test_build_explanation(self, engine):
        trace = engine.reason("Cosa causa i terremoti?")
        from core.causal_reasoning.models import DomainResult
        domain_result = DomainResult(domain="earth_science", confidence=0.95)
        explanation = engine.build_explanation(
            "Cosa causa i terremoti?", trace, domain_result)
        assert explanation.question == "Cosa causa i terremoti?"
        assert explanation.domain_identified == "earth_science"
        assert len(explanation.causal_chain) > 0
        assert explanation.confidence > 0


# ── Pipeline Integration ──

class TestPipelineIntegration:

    def test_causal_in_pipeline_output(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Cosa causa i terremoti?",
            embedding=emb,
        )
        assert "causal_reasoning" in result
        cr = result["causal_reasoning"]
        if cr is not None:
            assert "domain" in cr
            assert "confidence" in cr
            assert "status" in cr
            assert "conclusion" in cr

    def test_pipeline_trace_has_causal_step(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Perché il ghiaccio galleggia sull'acqua?",
            embedding=emb,
        )
        pipe = result.get("pipeline_trace", {}).get("pipeline", [])
        modules = [s.get("module", "") for s in pipe]
        assert "causal_reasoning" in modules

    def test_causal_only_for_causal_intent(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Qual è la capitale d'Italia?",
            embedding=emb,
        )
        cr = result.get("causal_reasoning")
        assert cr is None

    def test_causal_after_grounding(self):
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        emb = np.zeros(384)
        result = router.process(
            query="Cosa causa i terremoti?",
            embedding=emb,
        )
        pipe = result.get("pipeline_trace", {}).get("pipeline", [])
        modules = [s.get("module", "") for s in pipe]
        assert "knowledge_grounding" in modules
        assert "causal_reasoning" in modules
        grd_idx = next(i for i, m in enumerate(modules) if m == "knowledge_grounding")
        cs_idx = next(i for i, m in enumerate(modules) if m == "causal_reasoning")
        assert cs_idx > grd_idx, "causal reasoning should run after knowledge grounding"
