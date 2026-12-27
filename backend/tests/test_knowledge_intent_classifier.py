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


class TestExplanationInterrogativeForms:
    """The SAME copular interrogative in its analytic and fronted forms.

    Regression for a measured routing defect: the router's domain-knowledge
    path (``KnowledgeIntentClassifier.classify`` -> ``intent.confidence >= 0.3``
    AND a resolved ``intent.domain``) was reachable only through the elided
    ``cos'<è>`` *follow* form. Two common phrasings of the SAME question fell
    back to the ``confidence=0.15`` default and never reached the KG even when
    the knowledge was present. This is not a blacklist: both shapes are the
    morphology of one interrogative.
    """

    @pytest.mark.parametrize("query", [
        "cos'è Vantora?",       # elided, follow form (baseline)
        "che cos'è Vantora?",   # elided, explicit "che"
        "che cosa è Vantora",   # analytic + "che"
        "cosa è Vantora?",      # analytic
        "cos'e Vantora",        # elided, unaccented
    ])
    def test_copular_follow_forms_resolve_the_domain(self, classifier, query):
        r = classifier.classify(query)
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "vantora"
        assert r.confidence >= 0.3

    @pytest.mark.parametrize("query", ["Vantora, cos'è?", "Vantora cos'è?"])
    def test_fronted_domain_is_extracted(self, classifier, query):
        r = classifier.classify(query)
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "vantora"
        assert r.confidence >= 0.3

    def test_plural_copula_form(self, classifier):
        r = classifier.classify("cosa sono i buchi neri?")
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "buchi neri"

    def test_ambiguous_unaccented_conjunction_is_not_a_marker(self, classifier):
        # "cosa e dove" == "what and where": no copula, must not be hijacked.
        r = classifier.classify("cosa e dove")
        assert r.domain is None
        assert r.confidence < 0.3

    # ── Measured defect: the ASCII spellings of "è" lost the domain ──────
    # Before the fix the interrogative MATCHED (conf 0.795) but the domain
    # extractor returned None, so ``_check_domain_knowledge`` never entered the
    # KG branch and the same question degraded from ``domain_knowledge`` /
    # ``knowledge_graph`` to ``hypothesis`` / ``file+memory``. Measured on the
    # live runtime: only the accented form (or "cos'e " without the trailing
    # apostrophe) reached the graph.
    @pytest.mark.parametrize("query", [
        "cos'e' Vantora",        # "è" rendered as "e'"
        "che cos'e' Vantora",    # …with the explicit "che"
        "cos e Vantora",         # apostrophe omitted entirely
        "cosa e Vantora",        # analytic with a bare "e"
        "che cosa e Vantora",    # analytic + "che" + bare "e"
    ])
    def test_ascii_accent_copula_resolves_the_domain(self, classifier, query):
        r = classifier.classify(query)
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "vantora", (
            f"{query!r} matched {r.matched_pattern!r} but lost the domain"
        )
        assert r.confidence >= 0.3

    @pytest.mark.parametrize("query", ["chi è Vantora?", "chi e' Vantora?"])
    def test_identity_interrogative_resolves_the_domain(self, classifier, query):
        r = classifier.classify(query)
        assert r.category == KnowledgeIntentCategory.EXPLANATION_QUERY
        assert r.domain == "vantora"
        assert r.confidence >= 0.3

    @pytest.mark.parametrize("query", [
        # The identity interrogative must not swallow a role shape.
        "chi è lo sviluppatore di Vantora?",
        # No copula at all.
        "chi e cosa?",
        "chi sei?",
        # Mathematics: "cos e sin" are functions, not a copula.
        "cos e sin sono funzioni",
    ])
    def test_identity_interrogative_guards(self, classifier, query):
        r = classifier.classify(query)
        if "sviluppatore" in query:
            assert r.domain == "vantora"
        else:
            assert r.domain is None, f"{query!r} was hijacked as domain {r.domain!r}"
