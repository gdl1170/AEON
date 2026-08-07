"""Tests for the Semantic Relevance Validator (SRV).

Tests:
1. Query "Sistema Solare" → documents about TCP/IP, Ethernet, ARP → all rejected
2. Query "Sistema Solare" → documents about planets, sun, orbits → accepted
3. Query "Cos'è una rete neurale?" → document about Neural Networks → accepted
4. Query "Cos'è una rete neurale?" → document about Ethernet → rejected
5. Backward compatibility: REST endpoints unchanged
"""

import numpy as np
import pytest

from core.evolutionary_memory import KnowledgeItem
from core.relevance.domain_alignment import DomainAlignment
from core.relevance.relevance_score import RelevanceScoreEngine
from core.relevance.retrieval_validator import RetrievalValidator
from core.relevance.semantic_relevance_validator import (
    SemanticRelevanceValidator,
)
from core.relevance.topic_similarity import TopicSimilarity


@pytest.fixture
def embed_fn():
    return lambda x: np.zeros(384)


@pytest.fixture
def domain_alignment():
    return DomainAlignment()


@pytest.fixture
def score_engine():
    engine = RelevanceScoreEngine()
    engine.set_weights({
        "domain_alignment": 0.30,
        "semantic_similarity": 0.25,
        "concept_overlap": 0.20,
        "ontology_similarity": 0.15,
        "intent_match": 0.10,
    })
    return engine


@pytest.fixture
def retrieval_validator():
    return RetrievalValidator(threshold=0.35)


@pytest.fixture
def validator(embed_fn, domain_alignment, score_engine, retrieval_validator):
    topic_sim = TopicSimilarity(embed_fn=embed_fn)
    return SemanticRelevanceValidator(
        embed_fn=embed_fn,
        domain_alignment=domain_alignment,
        topic_similarity=topic_sim,
        score_engine=score_engine,
        retrieval_validator=retrieval_validator,
        threshold=0.35,
        max_retries=2,
    )


def make_item(content: str, confidence: float = 0.7, source: str = "test") -> KnowledgeItem:
    return KnowledgeItem(
        id=f"srv_item_{hash(content) % 100000}",
        content=content,
        embedding=np.zeros(384),
        confidence=confidence,
        creation_time=0,
        last_access=0,
        access_count=1,
        source=source,
    )


class TestDomainAlignment:

    def test_astronomy_domain(self, domain_alignment):
        domain, conf = domain_alignment.classify("Parlami del Sistema Solare")
        assert domain == "astronomy"
        assert conf > 0

    def test_technology_domain(self, domain_alignment):
        domain, conf = domain_alignment.classify("TCP IP protocollo di rete Ethernet")
        assert domain == "technology"
        assert conf > 0

    def test_astronomy_vs_technology_alignment(self, domain_alignment):
        result = domain_alignment.align("astronomy", "technology")
        assert result.score < 0.1
        assert result.compatible is False

    def test_same_domain_alignment(self, domain_alignment):
        result = domain_alignment.align("astronomy", "astronomy")
        assert result.score == 1.0
        assert result.compatible is True

    def test_related_domain_alignment(self, domain_alignment):
        result = domain_alignment.align("computer_science", "technology")
        assert result.score >= 0.5
        assert result.compatible is True


class TestRetrievalValidator:

    def test_all_rejected(self, retrieval_validator, validator):
        from core.relevance.models import SemanticRelevanceResult
        results = [
            SemanticRelevanceResult(
                query="test", query_domain="astronomy",
                document_content="TCP IP Ethernet", document_domain="technology",
                overall_score=0.1,
            ),
            SemanticRelevanceResult(
                query="test", query_domain="astronomy",
                document_content="Routing protocols", document_domain="technology",
                overall_score=0.05,
            ),
        ]
        report = retrieval_validator.validate(results)
        assert report.all_rejected
        assert report.recommended_action == "retry"

    def test_all_accepted(self, retrieval_validator, validator):
        from core.relevance.models import SemanticRelevanceResult
        results = [
            SemanticRelevanceResult(
                query="test", query_domain="astronomy",
                document_content="Il Sole è una stella", document_domain="astronomy",
                overall_score=0.85,
            ),
            SemanticRelevanceResult(
                query="test", query_domain="astronomy",
                document_content="Marte è un pianeta", document_domain="astronomy",
                overall_score=0.80,
            ),
        ]
        report = retrieval_validator.validate(results)
        assert report.all_accepted
        assert report.recommended_action == "proceed"


class TestSemanticRelevanceValidator:

    # Test 1: astronomy query → networking documents → ALL REJECTED
    def test_solar_system_networking_all_rejected(self, validator):
        query = "Parlami del Sistema Solare"
        concepts = ["sole", "pianeti", "orbite", "marte", "giove"]
        chunks = [
            make_item("TCP IP è un protocollo di comunicazione a pacchetto"),
            make_item("Ethernet è una tecnologia per reti locali"),
            make_item("ARP è un protocollo di risoluzione degli indirizzi"),
        ]
        report, gap = validator.validate(query, concepts, chunks)
        assert report.all_rejected
        assert gap is not None
        assert gap.expected_domain == "astronomy"
        assert "technology" in gap.retrieved_domains
        assert report.recommended_action == "retry"

    # Test 2: astronomy query → astronomy documents → ALL ACCEPTED
    def test_solar_system_astronomy_all_accepted(self, validator):
        query = "Parlami del Sistema Solare"
        concepts = ["sole", "pianeti", "orbite", "marte", "giove"]
        chunks = [
            make_item("Il Sistema Solare è composto dal Sole e dai pianeti che orbitano attorno"),
            make_item("Marte è il quarto pianeta del sistema solare"),
            make_item("Le orbite dei pianeti sono ellittiche"),
            make_item("Gli asteroidi si trovano nella fascia principale tra Marte e Giove"),
        ]
        report, gap = validator.validate(query, concepts, chunks)
        assert report.all_accepted
        assert gap is None

    # Test 3: neural network query → neural network document → ACCEPTED
    def test_neural_network_accepted(self, validator):
        query = "Cos'è una rete neurale?"
        concepts = ["rete neurale", "intelligenza artificiale", "deep learning"]
        chunks = [
            make_item("Una rete neurale è un modello computazionale ispirato al cervello umano"),
        ]
        report, gap = validator.validate(query, concepts, chunks)
        assert report.all_accepted
        assert gap is None

    # Test 4: neural network query → ethernet document → REJECTED
    def test_neural_network_ethernet_rejected(self, validator):
        query = "Cos'è una rete neurale?"
        concepts = ["rete neurale", "intelligenza artificiale", "deep learning"]
        chunks = [
            make_item("Ethernet è una famiglia di tecnologie per reti locali cablate"),
        ]
        report, gap = validator.validate(query, concepts, chunks)
        assert report.all_rejected
        assert gap is not None

    # Test 5: mixed relevance → partial acceptance
    def test_mixed_relevance(self, validator):
        query = "Parlami del Sistema Solare"
        concepts = ["sole", "pianeti", "orbite"]
        chunks = [
            make_item("Il Sistema Solare contiene otto pianeti"),
            make_item("Ethernet è una tecnologia di rete"),
            make_item("Marte ha due satelliti naturali"),
        ]
        report, gap = validator.validate(query, concepts, chunks)
        assert report.validated_documents
        assert report.rejected_documents
        assert len(report.validated_documents) >= 1
        assert len(report.rejected_documents) >= 1


class TestKnowledgeGap:

    def test_knowledge_gap_structured_response(self, validator):
        query = "Parlami del Sistema Solare"
        concepts = ["sole", "pianeti"]
        chunks = [
            make_item("TCP IP è un protocollo di rete"),
        ]
        report, gap = validator.validate(query, concepts, chunks)
        assert gap is not None
        assert "astronomy" in gap.expected_domain
        assert gap.suggested_actions
        assert gap.confidence >= 0.0


class TestBackwardCompatibility:

    def test_relevance_score_weights_configurable(self):
        engine = RelevanceScoreEngine()
        assert engine.weights["domain_alignment"] == 0.30
        assert engine.weights["semantic_similarity"] == 0.25
        engine.set_weights({
            "domain_alignment": 0.40,
            "semantic_similarity": 0.20,
            "concept_overlap": 0.20,
            "ontology_similarity": 0.10,
            "intent_match": 0.10,
        })
        assert engine.weights["domain_alignment"] == 0.40

    def test_retrieval_validator_threshold_configurable(self):
        rv = RetrievalValidator(threshold=0.5)
        assert rv.threshold == 0.5
        rv.set_threshold(0.7)
        assert rv.threshold == 0.7

    def test_retrieval_validator_custom_threshold(self):
        rv = RetrievalValidator(threshold=0.8)
        from core.relevance.models import SemanticRelevanceResult
        results = [
            SemanticRelevanceResult(
                overall_score=0.7,
            ),
        ]
        report = rv.validate(results)
        assert report.all_rejected
        rv.set_threshold(0.6)
        report = rv.validate(results)
        assert report.all_accepted
