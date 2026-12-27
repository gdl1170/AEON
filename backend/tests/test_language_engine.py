from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.language_acquisition_engine import LanguageAcquisitionEngine


def dummy_embed(text: str) -> np.ndarray:
    return np.random.randn(64) * 0.1


class TestLanguageAcquisitionEngine:
    def setup_method(self):
        self.engine = LanguageAcquisitionEngine(embed_fn=dummy_embed)

    def test_dictionary_loaded(self):
        assert self.engine.state.dictionary_size > 0
        assert len(self.engine.tokens) > 0
        assert "it" in self.engine.tokens
        assert "en" in self.engine.tokens

    def test_italian_grammar_loaded(self):
        assert self.engine.state.grammar_rules > 0
        assert len(self.engine.get_grammar_productions()) > 0
        assert len(self.engine.get_grammar_rules()) > 0

    def test_multilingual_mappings_loaded(self):
        assert self.engine.state.multilingual_mappings > 0
        assert len(self.engine.get_multilingual_mappings()) > 0

    def test_get_token_found(self):
        token = self.engine.get_token("cane", "it")
        assert token is not None
        assert token.symbol == "cane"
        assert token.pos == "noun"

    def test_get_token_not_found(self):
        token = self.engine.get_token("xyzabc", "it")
        assert token is None

    def test_get_meaning_vector(self):
        emb = self.engine.get_meaning_vector("cane", "it")
        assert emb is not None
        assert len(emb) == 64

    def test_parse_sentence_known_words(self):
        result = self.engine.parse_sentence("il cane corre", "it")
        assert result["word_count"] == 3
        assert result["known_words"] > 0
        assert "sentence_type" in result

    def test_parse_sentence_with_unknown(self):
        result = self.engine.parse_sentence("xyz zyx", "it")
        assert len(result["unknown_words"]) > 0

    def test_generate_language_known_concept(self):
        result = self.engine.generate_language("cane", "it", "statement")
        assert isinstance(result, dict)
        assert len(result["text"]) > 0

    def test_generate_language_unknown_word(self):
        result = self.engine.generate_language("xyzabc", "it", "statement")
        assert isinstance(result, dict) and "don't have" in result["text"]

    def test_learn_new_word(self):
        token = self.engine.learn_new_word(
            "testword", context="test", language="it", meaning="a test",
        )
        assert token.symbol == "testword"
        retrieved = self.engine.get_token("testword", "it")
        assert retrieved is not None
        assert retrieved.definition == "a test"

    def test_learn_existing_word_strengthens(self):
        self.engine.get_token("cane", "it")
        freq_before = self.engine.tokens["it"]["cane"].frequency
        conf_before = self.engine.tokens["it"]["cane"].confidence
        self.engine.learn_new_word("cane", language="it")
        freq_after = self.engine.tokens["it"]["cane"].frequency
        conf_after = self.engine.tokens["it"]["cane"].confidence
        assert conf_after >= conf_before
        assert freq_after > freq_before

    def test_learn_from_context(self):
        emb = np.random.randn(64)
        result = self.engine.learn_from_context("unknown word xyz", emb, "en")
        assert "words_learned" in result
        assert result["total_vocabulary"] > 0

    def test_get_word_meaning(self):
        meaning = self.engine.get_word_meaning("love", "en")
        assert meaning["found"] is True

    def test_get_word_meaning_not_found(self):
        meaning = self.engine.get_word_meaning("nosuchword", "en")
        assert meaning["found"] is False

    def test_translate_text(self):
        result = self.engine.translate_text("il cane", "it", "en")
        assert len(result["translated"]) > 0

    def test_get_vocabulary(self):
        vocab = self.engine.get_vocabulary("it", min_confidence=0.0, sort_by="confidence")
        assert len(vocab) > 0

    def test_language_state_analysis(self):
        state = self.engine.analyze_language_state()
        assert "vocabulary_size" in state
        assert "grammar_rules" in state
        assert "composite_score" in state

    def test_language_to_neural_mapping(self):
        mapping = self.engine.language_to_neural_mapping("it")
        assert mapping["language"] == "it"
        assert mapping["total_entries"] > 0

    def test_utterance_tracking(self):
        initial = self.engine.state.total_utterances_processed
        self.engine.parse_sentence("test")
        assert self.engine.state.total_utterances_processed > initial

    def test_learned_terms_count(self):
        initial = self.engine.state.learned_terms
        self.engine.learn_new_word("wordtest1", language="it")
        assert self.engine.state.learned_terms == initial + 1

    def test_new_terms_queue(self):
        initial = len(self.engine.get_new_terms())
        self.engine.parse_sentence("wordxyztest123")
        assert len(self.engine.get_new_terms()) > initial

    def test_grammar_productions_valid(self):
        prods = self.engine.get_grammar_productions()
        for p in prods:
            assert hasattr(p, "lhs")
            assert hasattr(p, "rhs")

    def test_morphology_rules(self):
        rules = self.engine.get_morphology_rules()
        assert "it" in rules
        assert "en" in rules

    def test_token_usage(self):
        freq_before = self.engine.tokens["it"]["cane"].frequency
        self.engine.get_token("cane", "it")
        assert self.engine.tokens["it"]["cane"].frequency == freq_before + 1

    def test_classify_sentence(self):
        r = self.engine.parse_sentence("chi sei?", "it")
        assert r["sentence_type"] == "interrogative"

    def test_classify_imperative(self):
        r = self.engine.parse_sentence("vai via!", "it")
        assert r["sentence_type"] == "imperative"

    def test_unknown_words_in_parse(self):
        r = self.engine.parse_sentence("glorp blarg", "it")
        assert len(r["unknown_words"]) == 2

    def test_word_confidence_grows(self):
        init = self.engine.tokens["it"]["cane"].confidence
        for _ in range(5):
            self.engine.get_token("cane", "it")
        assert self.engine.tokens["it"]["cane"].confidence >= init

    def test_guessed_pos(self):
        assert self.engine._guess_pos("correre", "it") == "verb"

    def test_sentence_structure(self):
        r = self.engine.parse_sentence("io mangio la mela", "it")
        assert "structure" in r

    def test_to_dict_serializable(self):
        d = self.engine.to_dict()
        assert "state" in d
        assert "tokens" in d
        assert "productions" in d
