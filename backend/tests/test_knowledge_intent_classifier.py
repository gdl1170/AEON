"""KnowledgeIntentClassifier tests — rule-based, no LLM."""

import pytest

from core.knowledge_intent_classifier import (
    KnowledgeIntentCategory,
    KnowledgeIntentClassifier,
)


@pytest.fixture()
def classifier():
    return KnowledgeIntentClassifier()


class TestDomainQuery:
    def test_cosa_conosci_di(self, classifier):
        r = classifier.classify("cosa conosci di Python?")
        assert r.category == KnowledgeIntentCategory.DOMAIN_QUERY
        assert r.domain == "python"
        assert r.confidence >= 0.3

    def test_cosa_sai_su(self, classifier):
        r = classifier.classify("cosa sai su Python?")
        assert r.category == KnowledgeIntentCategory.DOMAIN_QUERY
        assert r.domain == "python"

    def test_che_cosa_conosci_riguardo(self, classifier):
        r = classifier.classify("che cosa conosci riguardo l'IA?")
        assert r.category == KnowledgeIntentCategory.DOMAIN_QUERY
        assert r.domain == "ia"

    def test_quali_conoscenze_hai(self, classifier):
        r = classifier.classify("quali conoscenze hai su Python")
        assert r.category == KnowledgeIntentCategory.DOMAIN_QUERY
        assert r.domain == "python"

    def test_quanto_conosci_linguaggio(self, classifier):
        r = classifier.classify("quanto conosci il linguaggio Go")
        assert r.category == KnowledgeIntentCategory.DOMAIN_QUERY
        assert r.domain == "go"


class TestCreationQuery:
    def test_puoi_creare_un_corso(self, classifier):
        r = classifier.classify("puoi creare un corso Python?")
        assert r.category == KnowledgeIntentCategory.CREATION_QUERY
        assert r.domain == "python"

    def test_crea_percorso(self, classifier):
        r = classifier.classify("crea un percorso di studio Python")
        assert r.category == KnowledgeIntentCategory.CREATION_QUERY
        assert r.domain == "python"

    def test_corso_di_python_avanzato(self, classifier):
        r = classifier.classify("puoi creare un corso di Python avanzato?")
        assert r.category == KnowledgeIntentCategory.CREATION_QUERY
        assert r.domain == "python avanzato"


class TestExplanationQuery:
    def test_spiegami_cose(self, classifier):
        r = classifier.classify("spiegami cos'è la memoria?")
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "memoria"

    def test_spiega_concetto(self, classifier):
        r = classifier.classify("spiega il concetto di memoria")
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "memoria"

    def test_parlami_di(self, classifier):
        r = classifier.classify("parlami del machine learning")
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "machine learning"

    def test_cosa_significa(self, classifier):
        r = classifier.classify("cosa significa NLP")
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "nlp"


class TestEvolutionQuery:
    def test_come_sei_cambiato(self, classifier):
        r = classifier.classify("come sei cambiato?")
        assert r.category == KnowledgeIntentCategory.EVOLUTION_QUERY

    def test_cosa_hai_imparato(self, classifier):
        r = classifier.classify("cosa hai imparato di nuovo?")
        assert r.category == KnowledgeIntentCategory.EVOLUTION_QUERY


class TestEdgeCases:
    def test_no_domain_means_no_interception(self, classifier):
        r = classifier.classify("parlami di te")
        assert r.domain is None

    def test_stopword_domain_rejected(self, classifier):
        r = classifier.classify("cosa conosci di questo?")
        assert r.domain is None or r.domain != "questo"

    def test_short_domain_rejected(self, classifier):
        r = classifier.classify("cosa conosci di a?")
        assert r.domain is None

    def test_to_dict_roundtrip(self, classifier):
        r = classifier.classify("cosa conosci di Python?")
        d = r.to_dict()
        assert d["category"] == "domain_query"
        assert d["domain"] == "python"
        assert "matched_pattern" in d
