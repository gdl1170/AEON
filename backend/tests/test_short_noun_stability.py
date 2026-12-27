"""Short Italian nouns are concepts; abbreviations and function words are not.

``_semantic_stability`` gave every lowercase label of four letters or fewer a
stability of 0.3, below the 0.4 gate, so "vino", "lana", "orzo", "pila",
"mare", "sale" could never enter the graph: "La Norvalia produce vino e lana"
lost both objects, and "Alessandro Volta inventò la pila" (benchmark p056) was
refused for this reason alone. An Italian noun ends in a vowel; an abbreviation
("pag", "cfr", "etc") does not. The floor ``min_score = 0.55`` is unchanged.
"""
import pytest

from core.concept_validation_layer import ConceptValidationLayer


@pytest.mark.parametrize("word,ctx", [
    ("vino", "La Francia produce vino e formaggio."),
    ("lana", "La Norvalia produce grano e lana."),
    ("orzo", "Il campo produce orzo."),
    ("pila", "Alessandro Volta inventò la pila."),
    ("mare", "Il Velmora sfocia nel mare."),
    ("sale", "Il mare contiene sale."),
])
def test_short_noun_named_in_its_sentence_is_accepted(word, ctx):
    r = ConceptValidationLayer().validate(word, ctx)
    assert r["accepted"], r


@pytest.mark.parametrize("word", ["pag", "cfr", "etc", "fig", "post", "poi", "qui",
                                  "ora", "mai", "sia", "già", "sono", "era"])
def test_abbreviations_and_function_words_stay_refused(word):
    r = ConceptValidationLayer().validate(word, f"Vedi {word} sotto.")
    assert not r["accepted"], r


def test_floor_is_unchanged():
    assert ConceptValidationLayer().min_score == 0.55
