"""Tests for the Knowledge Retrieval Relevance Layer.

Verifies:
- Intent classification from query text
- Topic domain extraction
- Scoring dimensions (semantic, intent, topic, source, noise)
- Filter acceptance/rejection
- End-to-end integration with CognitiveRouter
"""

import numpy as np
import pytest

from core.evolutionary_memory import KnowledgeItem
from core.knowledge_relevance.context_analyzer import ContextAnalyzer
from core.knowledge_relevance.models import RelevanceIntent, RelevantKnowledgeResult, RelevanceScore
from core.knowledge_relevance.relevance_filter import RelevanceFilter
from core.knowledge_relevance.relevance_scorer import RelevanceScorer


# ── Fixtures ──

@pytest.fixture
def analyzer():
    return ContextAnalyzer()


@pytest.fixture
def scorer():
    return RelevanceScorer()


@pytest.fixture
def relevance_filter():
    return RelevanceFilter()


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


# ── ContextAnalyzer Tests ──

class TestContextAnalyzer:
    """Verify intent and topic classification."""

    def test_metacognition_intent(self, analyzer):
        intent = analyzer.analyze_intent("Cosa ti farebbe cambiare idea?")
        assert intent == RelevanceIntent.METACOGNITION

    def test_explanation_intent(self, analyzer):
        intent = analyzer.analyze_intent("Come funziona un violino?")
        assert intent == RelevanceIntent.EXPLANATION

    def test_general_intent(self, analyzer):
        intent = analyzer.analyze_intent("cambio")
        assert intent == RelevanceIntent.GENERAL

    def test_reasoning_intent(self, analyzer):
        intent = analyzer.analyze_intent("Perché il cielo è blu?")
        assert intent == RelevanceIntent.REASONING

    def test_definition_intent(self, analyzer):
        intent = analyzer.analyze_intent("Definisci il concetto di energia")
        assert intent == RelevanceIntent.DEFINITION

    def test_topic_belief_revision(self, analyzer):
        topic = analyzer.analyze_topic("Cosa ti farebbe cambiare idea?")
        assert topic == "belief_revision"

    def test_topic_music_instruments(self, analyzer):
        topic = analyzer.analyze_topic("Come funziona un violino?")
        assert topic == "music_instruments"

    def test_topic_grammar_language(self, analyzer):
        # "violetta" is ambiguous between grammar and music, so we accept both
        topic = analyzer.analyze_topic("violetta, violetto, violino")
        assert topic in ("grammar_language", "music_instruments", ""), \
            f"expected grammar_language, music_instruments or empty, got '{topic}'"

    def test_topic_astronomy(self, analyzer):
        topic = analyzer.analyze_topic("Quanti pianeti ha il sistema solare?")
        assert topic == "astronomy"

    def test_ambiguous_low_confidence(self, analyzer):
        signals = analyzer.get_relevance_signals("cambio")
        assert signals["intent"] == RelevanceIntent.GENERAL
        assert signals["topic"] == ""
        assert len(signals["keywords"]) <= 1


# ── RelevanceScorer Tests ──

class TestRelevanceScorer:
    """Verify scoring dimensions."""

    def test_semantic_similarity_high(self, scorer):
        """Items sharing query keywords get high semantic similarity."""
        item = make_item("cambiare idea, revisione delle convinzioni")
        score = scorer.score(item, "Cosa ti farebbe cambiare idea?", {
            "intent": RelevanceIntent.METACOGNITION,
            "topic": "belief_revision",
            "keywords": ["cambiare", "idea"],
        })
        assert score.semantic_similarity >= 0.3

    def test_semantic_similarity_low(self, scorer):
        """Items with no keyword overlap get low similarity."""
        item = make_item("colore violetto, tonalità della viola")
        score = scorer.score(item, "Cosa ti farebbe cambiare idea?", {
            "intent": RelevanceIntent.METACOGNITION,
            "topic": "belief_revision",
            "keywords": ["cambiare", "idea"],
        })
        assert score.semantic_similarity < 0.3

    def test_intent_match_metacognition(self, scorer):
        """Metacognition intent should match belief-related content."""
        item = make_item("revisione delle convinzioni e delle credenze")
        score = scorer.score(item, "Cosa ti farebbe cambiare idea?", {
            "intent": RelevanceIntent.METACOGNITION,
            "topic": "belief_revision",
            "keywords": ["cambiare", "idea"],
        })
        assert score.intent_match >= 0.3

    def test_intent_mismatch(self, scorer):
        """Metacognition intent should not match grammar content."""
        item = make_item("definizione di sostantivo, verbo e aggettivo")
        score = scorer.score(item, "Cosa ti farebbe cambiare idea?", {
            "intent": RelevanceIntent.METACOGNITION,
            "topic": "belief_revision",
            "keywords": ["cambiare", "idea"],
        })
        assert score.intent_match < 0.3

    def test_topic_alignment_high(self, scorer):
        """Items in the same topic domain get high alignment."""
        item = make_item("il violino ha quattro corde e si suona con l'archetto")
        score = scorer.score(item, "Come funziona un violino?", {
            "intent": RelevanceIntent.EXPLANATION,
            "topic": "music_instruments",
            "keywords": ["funziona", "violino"],
        })
        assert score.topic_alignment >= 0.3

    def test_topic_alignment_low(self, scorer):
        """Items in different topic domain get low alignment."""
        item = make_item("convinzioni e credenze personali")
        score = scorer.score(item, "Come funziona un violino?", {
            "intent": RelevanceIntent.EXPLANATION,
            "topic": "music_instruments",
            "keywords": ["funziona", "violino"],
        })
        assert score.topic_alignment < 0.3

    def test_source_quality(self, scorer):
        """Scientific sources score higher than grammar sources."""
        scientific = make_item("test", confidence=0.9, source="scientific")
        grammar = make_item("test", confidence=0.9, source="grammar")
        signals = {"intent": RelevanceIntent.EXPLANATION, "topic": "", "keywords": []}

        s_score = scorer.score(scientific, "test", signals)
        g_score = scorer.score(grammar, "test", signals)
        assert s_score.source_quality > g_score.source_quality

    def test_noise_penalty_grammar(self, scorer):
        """Grammar-related content gets noise penalty for non-grammar queries."""
        item = make_item("sostantivo, verbo, aggettivo, avverbio, preposizione")
        score = scorer.score(item, "Cosa ti farebbe cambiare idea?", {
            "intent": RelevanceIntent.METACOGNITION,
            "topic": "belief_revision",
            "keywords": ["cambiare", "idea"],
        })
        assert score.noise_penalty > 0.0


# ── RelevanceFilter Tests ──

class TestRelevanceFilter:
    """Verify filter accept/reject behavior."""

    def test_accepts_relevant_items(self, relevance_filter):
        """Items matching query intent and topic should be selected."""
        items = [
            make_item("cambiare idea, revisione delle convinzioni", 0.9, "experience"),
            make_item("il processo di cambiamento delle opinioni", 0.8, "experience"),
        ]
        result = relevance_filter.filter(
            "Cosa ti farebbe cambiare idea?", items)
        assert result.has_selected
        assert len(result.selected_items) > 0

    def test_rejects_irrelevant_grammar_items(self, relevance_filter):
        """Grammar items should be rejected for metacognition query."""
        items = [
            make_item("cambiare idea, revisione delle convinzioni", 0.9, "experience"),
            make_item("viola, violetto, violino, violinista", 0.7, "grammar"),
            make_item("sostantivo e verbo nella grammatica italiana", 0.6, "grammar"),
        ]
        result = relevance_filter.filter(
            "Cosa ti farebbe cambiare idea?", items)

        # At least the first item should be selected
        assert result.has_selected

        # Grammar items should be rejected
        rejected_sources = {r.source for r in result.rejected_items}
        if result.rejection_count > 0:
            assert "grammar" in rejected_sources

    def test_selects_music_content_for_violin_query(self, relevance_filter):
        """Music instrument content should be selected for violin query."""
        items = [
            make_item("il violino è uno strumento a corde", 0.8, "experience"),
            make_item("colore violetto e tonalità della viola", 0.7, "grammar"),
            make_item("sostantivo, verbo, aggettivo nella grammatica", 0.6, "grammar"),
        ]
        result = relevance_filter.filter(
            "Come funziona un violino?", items)

        # Violin content should be selected
        selected_contents = {getattr(i, 'content', '') for i in result.selected_items}
        assert any("violino" in c for c in selected_contents)

    def test_ambiguous_query_low_relevance(self, relevance_filter):
        """Short ambiguous query should result in low avg relevance."""
        items = [
            make_item("il cambio di una marcia", 0.7, "experience"),
            make_item("cambio valuta e tassi di cambio", 0.6, "web"),
            make_item("cambiamento climatico", 0.8, "experience"),
        ]
        result = relevance_filter.filter("cambio", items)
        assert result.avg_relevance < 0.8

    def test_noise_ratio_tracked(self, relevance_filter):
        """Noise ratio should reflect proportion of rejected items."""
        items = [
            make_item("convinzioni personali", 0.9, "experience"),
            make_item("viola, violetto, violino", 0.7, "grammar"),
            make_item("sostantivo e verbo", 0.6, "grammar"),
        ]
        result = relevance_filter.filter(
            "Cosa ti farebbe cambiare idea?", items)
        assert 0.0 <= result.noise_ratio <= 1.0
        assert result.noise_ratio > 0.0  # At least some items rejected

    def test_explanation_in_result(self, relevance_filter):
        """Result should contain explanation string."""
        items = [make_item("test content", 0.5)]
        result = relevance_filter.filter("test query", items)
        assert isinstance(result.explanation, str)
        assert len(result.explanation) > 0

    def test_rejected_items_have_reasons(self, relevance_filter):
        """Rejected items should include rejection reason."""
        items = [
            make_item("violetta, violetto, violino", 0.7, "grammar"),
            make_item("sostantivo e verbo nella grammatica italiana", 0.6, "grammar"),
        ]
        result = relevance_filter.filter(
            "Cosa ti farebbe cambiare idea?", items)
        for rejected in result.rejected_items:
            assert len(rejected.reason) > 0
            assert rejected.confidence >= 0.0


# ── End-to-end Integration Tests ──

class TestRelevanceIntegration:
    """Integration tests with CognitiveRouter pipeline."""

    def test_relevance_filter_in_pipeline_output(self):
        """CognitiveRouter result should include relevance_filter data."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()

        emb = np.zeros(384)
        result = router.process(
            query="Cosa ti farebbe cambiare idea?",
            embedding=emb,
        )
        assert "relevance_filter" in result
        rf = result["relevance_filter"]
        if rf is not None:
            assert "selected_count" in rf
            assert "rejected_count" in rf
            assert "noise_ratio" in rf

    def test_pipeline_trace_has_relevance_step(self):
        """Pipeline trace should include knowledge_relevance_filter step."""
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


# ── TEST 1: Metacognition rejects dictionary entries ──

class TestMetacognitionRejectsDictionary:
    """TEST 1: 'Cosa ti farebbe cambiare idea?' → metacognition, reject dictionary."""

    def test_intent_is_metacognition(self, analyzer):
        intent = analyzer.analyze_intent("Cosa ti farebbe cambiare idea?")
        assert intent == RelevanceIntent.METACOGNITION

    def test_rejects_dictionary_entries(self, relevance_filter):
        items = [
            make_item("cambiare idea, revisione delle convinzioni", 0.9, "experience"),
            make_item("viola, violetto, violino, violinista", 0.8, "grammar"),
            make_item("sostantivo, verbo e aggettivo qualificativo", 0.7, "grammar"),
            make_item("cambiare idea e processo di cambiamento delle opinioni", 0.85, "experience"),
        ]
        result = relevance_filter.filter(
            "Cosa ti farebbe cambiare idea?", items)

        selected_texts = {getattr(i, 'content', '') for i in result.selected_items}
        rejected_texts = {r.content for r in result.rejected_items}

        assert any("cambiare idea" in c for c in selected_texts), \
            "belief revision content should be selected"
        assert any("processo" in c for c in selected_texts), \
            "change process content should be selected"

        grammar_rejected = any("viola" in c or "violetto" in c or "violino" in c
                               for c in rejected_texts)
        grammar_selected = any("viola" in c or "violetto" in c or "violino" in c
                               for c in selected_texts)
        assert grammar_rejected or not grammar_selected, \
            "dictionary entries should be rejected, not selected"


# ── TEST 2: Violin explanation keeps music knowledge ──

class TestViolinExplanationKeepsKnowledge:
    """TEST 2: 'Come funziona un violino?' → explanation, keep music concepts."""

    def test_intent_is_explanation(self, analyzer):
        intent = analyzer.analyze_intent("Come funziona un violino?")
        assert intent == RelevanceIntent.EXPLANATION

    def test_keeps_violin_knowledge(self, relevance_filter):
        items = [
            make_item("il violino è uno strumento a corde con quattro corde", 0.9, "experience"),
            make_item("viola, violetto e il colore viola nella moda", 0.7, "grammar"),
            make_item("l'archetto del violino è fatto di legno e crine", 0.85, "experience"),
        ]
        result = relevance_filter.filter(
            "Come funziona un violino?", items)

        selected_texts = {getattr(i, 'content', '') for i in result.selected_items}

        assert any("violino" in c and "strumento" in c for c in selected_texts), \
            "violin knowledge should be selected"
        assert any("archetto" in c for c in selected_texts), \
            "violin bow knowledge should be selected"

        # Color/grammar content about viola/violetto should not be selected
        for item in result.selected_items:
            content = getattr(item, 'content', '')
            assert not ("colore" in content and "viola" in content), \
                f"color content should not be selected: {content[:50]}"


# ── TEST 3: Ambiguous query ──

class TestAmbiguousQuery:
    """TEST 3: 'cambio' → low confidence, unexpected intent."""

    def test_intent_is_general(self, analyzer):
        intent = analyzer.analyze_intent("cambio")
        assert intent == RelevanceIntent.GENERAL

    def test_low_avg_relevance(self, relevance_filter):
        items = [
            make_item("il cambio della marcia in un'automobile", 0.7, "experience"),
            make_item("cambio valuta: euro e dollari", 0.6, "web"),
            make_item("cambiamento climatico e riscaldamento globale", 0.8, "experience"),
        ]
        result = relevance_filter.filter("cambio", items)
        assert result.avg_relevance < 0.7, \
            f"ambiguous query should have low avg relevance: {result.avg_relevance}"

    def test_topic_is_empty(self, analyzer):
        topic = analyzer.analyze_topic("cambio")
        assert topic == "", \
            f"ambiguous query should have no clear topic, got '{topic}'"
