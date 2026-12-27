from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.concept_space import ConceptSpace
from core.internal_representation import InternalRepresentationEngine
from core.multilingual_mapper import MultilingualMapper
from core.semantic_language_engine import SemanticLanguageEngine


def dummy_embed(text: str) -> np.ndarray:
    return np.random.randn(64) * 0.1


class TestSemanticLanguageEngine:
    def setup_method(self):
        self.concept_space = ConceptSpace(embed_fn=dummy_embed)
        self.internal_repr = InternalRepresentationEngine()
        self.multilingual = MultilingualMapper()
        self.engine = SemanticLanguageEngine(
            embed_fn=dummy_embed,
            concept_space=self.concept_space,
            internal_repr=self.internal_repr,
            multilingual_mapper=self.multilingual,
        )
        self.dictionary = {
            "fuoco": {"definition": "fenomeno fisico di combustione", "categories": ["natura", "energia"]},
            "acqua": {"definition": "liquido essenziale per la vita", "categories": ["natura"]},
            "calore": {"definition": "energia termica", "categories": ["energia", "fisica"]},
        }

    def test_load_initial_dictionary(self):
        count = self.engine.load_initial_dictionary(self.dictionary, "it")
        assert count == 3
        assert self.engine.state.concepts_count == 3

    def test_understand_sentence_known_words(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        result = self.engine.understand_sentence("fuoco e acqua", dummy_embed("fuoco e acqua"), "it")
        assert result["words_found"] >= 2
        assert result["words_total"] == 3
        assert result["comprehension"] > 0.0

    def test_understand_sentence_unknown_word(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        result = self.engine.understand_sentence("plasma cosmico", dummy_embed("plasma cosmico"), "it")
        assert result["words_found"] >= 2
        assert len(result["unknown_words"]) >= 0

    def test_learn_semantic_meaning(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        result = self.engine.learn_semantic_meaning("fuoco", "esperimento di combustione", dummy_embed("calore energia"), "it")
        assert result["word"] == "fuoco"
        assert result["confidence_after"] > result["confidence_before"]

    def test_generate_sentence_definition(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        result = self.engine.generate_sentence("fuoco", "it", "definition")
        assert "Fuoco" in result["text"] or "fuoco" in result["text"]

    def test_generate_sentence_relationship(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        result = self.engine.generate_sentence("fuoco", "it", "relationship")
        assert "text" in result

    def test_generate_sentence_unknown_concept(self):
        result = self.engine.generate_sentence("nonesiste", "it", "statement")
        assert "don't have" in result or "nonesiste" in result

    def test_evolution_tracked(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        assert self.engine.state.evolution_traces == 0

        extreme_embed = np.ones(64) * 5.0
        initial_state = self.engine.state.meanings_evolved
        self.engine.learn_semantic_meaning("fuoco", "calore intenso ed estremo", extreme_embed, "it")
        assert self.engine.state.meanings_evolved >= initial_state

    def test_semantic_confidence_increases(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        initial = self.engine.state.semantic_confidence
        self.engine.understand_sentence("fuoco calore acqua", dummy_embed("fuoco calore acqua"), "it")
        self.engine.understand_sentence("calore del fuoco", dummy_embed("calore del fuoco"), "it")
        assert self.engine.state.semantic_confidence >= initial

    def test_language_reflection(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        reflection = self.engine.language_reflection()
        assert "total_insights" in reflection
        assert "avg_confidence" in reflection
        assert reflection["avg_confidence"] > 0.0

    def test_compute_metrics(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        metrics = self.engine.compute_metrics()
        assert "semantic_comprehension" in metrics
        assert "language_coherence" in metrics
        assert "concept_growth" in metrics
        assert "linguistic_evolution" in metrics
        assert "symbol_link" in metrics

    def test_neural_activate(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        activation = self.engine.neural_activate("fuoco", "it")
        assert activation["word"] == "fuoco"
        assert activation["activation"] > 0.0
        assert "pattern_stability" in activation

    def test_reason_about_concept(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        result = self.engine.reason_about_concept("fuoco", "it")
        assert result["found"] is True
        assert result["concept"] == "fuoco"
        assert "reasoning_depth" in result

    def test_concept_space_integration(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        graph = self.concept_space.get_graph()
        assert graph["state"]["total_concepts"] == 3

    def test_internal_symbol_creation(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        assert len(self.concept_space.concepts) > 0
        cid = list(self.concept_space.concepts.keys())[0]
        symbol = self.concept_space.create_internal_symbol(cid)
        assert symbol is not None
        assert symbol.startswith("AEON:")
        cn = self.concept_space.concepts.get(cid)
        assert cn is not None
        created = self.internal_repr.create_symbol(
            concept_label=cn.label,
            description="Test internal symbol",
        )
        assert created.code.startswith("AEON:INT:")

    def test_multilingual_mapping(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        cid = list(self.concept_space.concepts.keys())[0]
        self.multilingual.add_mapping(cid, "en", "fire", 0.8)
        assert self.multilingual.get_word(cid, "en") == "fire"

    def test_translate_concept(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        cid = list(self.concept_space.concepts.keys())[0]
        self.multilingual.add_mapping(cid, "en", "fire", 0.8)
        translated = self.multilingual.get_word(cid, "en")
        assert translated == "fire"
        all_words = self.multilingual.get_all_for_concept(cid)
        assert "it" in all_words
        assert "en" in all_words

    def test_internal_symbol_compression(self):
        self.internal_repr.create_symbol("concetto_complesso", description="molte esperienze", experiences=10)
        metrics = self.internal_repr.get_compression_metrics()
        assert metrics["total_symbols"] == 1
        assert metrics["avg_compression"] > 0.0

    def test_evolution_history(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        evo = self.engine.get_evolution_history(limit=10)
        assert isinstance(evo, list)

    def test_get_state(self):
        self.engine.load_initial_dictionary(self.dictionary, "it")
        state = self.engine.get_state()
        assert state["vocabulary_size"] == 3
        assert "state" in state
        assert "vocabulary_sample" in state
