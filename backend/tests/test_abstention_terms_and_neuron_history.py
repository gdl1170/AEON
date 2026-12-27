"""Abstention names each topic once, in query form; history counts every neuron.

Live probes on 2026-11-07 gave "Non possiedo ancora conoscenza consolidata su
nervoso, sistema nervoso?." and "... su sole, Sole, spegne.", and the engine
evolution history recorded one neuron fewer than the engine held.
"""
from core.cognitive_engine import CognitiveEngine
from core.cognitive_router import CognitiveRouter, _clean_topic_terms


def _answer(missing, query=""):
    router = CognitiveRouter.__new__(CognitiveRouter)
    return router._build_clean_insufficient_answer(missing, missing, query=query)


def test_trailing_punctuation_is_stripped():
    assert _clean_topic_terms(["nervoso?"]) == ["nervoso"]


def test_a_term_inside_a_longer_term_is_dropped():
    assert _clean_topic_terms(["nervoso", "sistema nervoso?"]) == ["sistema nervoso"]


def test_case_variants_are_merged_keeping_the_first():
    assert _clean_topic_terms(["sole", "Sole"]) == ["sole"]


def test_a_word_after_a_reflexive_clitic_is_a_verb_not_a_topic():
    q = "cosa succede se il Sole si spegne?"
    assert _clean_topic_terms(["sole", "Sole", "spegne"], q) == ["Sole"]


def test_a_term_holding_the_verb_is_dropped_and_the_full_name_kept():
    q = "Dove si trova l'Empire State Building?"
    terms = ["Empire", "State", "Building", "trova l'empire", "l'empire state",
             "state building", "l'empire state building"]
    assert _clean_topic_terms(terms, q) == ["Empire State Building"]


def test_an_elided_article_is_not_part_of_the_topic():
    assert _clean_topic_terms(["l'elio", "gas", "nobile", "gas nobile"],
                              "Cos'è l'elio, un gas nobile?") == ["elio", "gas nobile"]


def test_terms_made_of_the_same_words_are_one_topic():
    assert _clean_topic_terms(["due più", "più due"], "Quanto fa due più due?") == ["due più"]


def test_terms_overlapping_in_the_query_are_one_name():
    q = "Dove si trova l'Empire State Building?"
    assert _clean_topic_terms(["Empire State", "State Building"], q) == ["Empire State Building"]


def test_separate_terms_are_not_merged():
    assert _clean_topic_terms(["Linux", "Python"], "Python usa Linux?") == ["Linux", "Python"]


def test_a_kept_term_is_written_as_the_query_spells_it():
    assert _clean_topic_terms(["python"], "Cos'è il Python?") == ["Python"]


def test_without_the_clitic_the_same_word_is_kept():
    assert _clean_topic_terms(["spegne"], "spegne") == ["spegne"]


def test_operators_and_short_terms_are_dropped():
    assert _clean_topic_terms(["cosa", "di", "Python"]) == ["Python"]


def test_distinct_terms_keep_their_order():
    assert _clean_topic_terms(["Linux", "Python"]) == ["Linux", "Python"]


def test_abstention_text_has_no_duplicate_or_question_mark():
    text = _answer(["nervoso", "sistema nervoso?"])
    assert "su sistema nervoso." in text
    assert "?" not in text.split("su ", 1)[1]


def test_abstention_text_drops_the_verb():
    text = _answer(["sole", "Sole", "spegne"], query="cosa succede se il Sole si spegne?")
    assert text.endswith("conoscenza consolidata su Sole.")


def test_all_terms_dropped_falls_back_to_the_generic_sentence():
    text = _answer(["?", "di"])
    assert "conoscenza sufficiente per rispondere" in text


def test_evolution_history_counts_every_neuron():
    engine = CognitiveEngine()
    engine._record_snapshot("test")
    assert engine.evolution_history[-1]["neuron_count"] == len(engine.neurons)


def test_fragments_of_a_known_concept_are_not_named_as_unknown():
    router = CognitiveRouter.__new__(CognitiveRouter)
    q = "Perché Ultimate Raspberry usa Linux?"
    text = router._build_clean_insufficient_answer(
        [], ["Ultimate", "Raspberry", "Linux"], resolved_concepts=["Ultimate Raspberry"],
        unresolved_terms=["usa", "raspberry usa", "usa linux?"], query=q)
    assert "Conosco il concetto Ultimate Raspberry" in text
    assert "relativa a Linux" in text
    assert "raspberry usa" not in text.lower()


def test_question_words_at_the_edges_of_a_term_are_removed():
    q = "cos'è ZzqxwvPlugh?"
    assert _clean_topic_terms(["cos'è", "zzqxwvplugh", "cos'è zzqxwvplugh"], q) == ["ZzqxwvPlugh"]
