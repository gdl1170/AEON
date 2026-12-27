"""A word capitalised only because it opens a sentence is not an entity.

Recovery trial 2026-11-07: uploading files promoted "Every", "Only", "Let",
"Rejects", "Missing"... as concepts. The concept learner called every
capitalised word an entity, and entities skip the relation-anchor gate.
"""
import time

from core.concept_learning_engine import ConceptLearningEngine


def _entities(text):
    e = ConceptLearningEngine.__new__(ConceptLearningEngine)
    return [x["text"] for x in e._extract_entities(text, [], {"tokens": []}) if x["type"] == "entity"]


def test_sentence_initial_words_are_not_entities():
    assert _entities("Every unit is checked. Only real names count. Let it be.") == []


def test_a_name_seen_mid_sentence_is_an_entity():
    assert _entities("Newton studied light. The work of Newton changed physics.") == ["Newton"]


def test_a_multi_word_name_is_an_entity_anywhere():
    assert _entities("Impero Bizantino fu potente.") == ["Impero Bizantino"]


def test_after_a_line_break_or_bullet_is_a_sentence_start():
    assert _entities("note:\n  Rejects bad input.\n- Missing value") == []


def test_long_text_stays_linear():
    text = "Il Sole e la Luna sono astri. " * 20000
    t = time.time()
    _entities(text)
    assert time.time() - t < 5
