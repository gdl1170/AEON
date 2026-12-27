"""Definitions whose subject is a common noun reach the producer.

The copula branch of ``_classify_copula`` read "X è Y" only when every subject
word was capitalised, so "Il Triangolo è un poligono" was learnt and "Il
triangolo è un poligono" was dropped. Mathematics and logic are written almost
entirely in common-noun definitions; measured 2026-12-15, 9 of 10 sample
definitions produced no relation at all.

The new branch is deliberately narrow: a sentence that opens with the
subject (optionally after an article) and defines it with an indefinite
article ("è un/una ..."), or a universal quantifier ("ogni X è Y"). A
predicative adjective without "ogni" ("il problema è grave") and a subject
holding a relative or negative word stay unread.
"""
import pytest

from core.knowledge_extraction import extract_knowledge


def _triples(sentence):
    r = extract_knowledge(sentence, source="file:test")
    return [(x.subject, x.predicate, x.object) for x in r.relations]


@pytest.mark.parametrize("sentence,expected", [
    ("Il triangolo è un poligono.", ("triangolo", "is_a", "poligono")),
    ("Il modus ponens è una regola di inferenza.",
     ("modus ponens", "is_a", "regola di inferenza")),
    ("Il sillogismo è un ragionamento deduttivo.",
     ("sillogismo", "is_a", "ragionamento deduttivo")),
    ("L'insieme vuoto è un insieme senza elementi.",
     ("insieme vuoto", "is_a", "insieme senza elementi")),
    ("Un numero primo è un numero naturale.",
     ("numero primo", "is_a", "numero naturale")),
    ("Ogni uomo è mortale.", ("uomo", "is_a", "mortale")),
    ("Ogni quadrato è un rettangolo.", ("quadrato", "is_a", "rettangolo")),
])
def test_common_noun_definition_is_read(sentence, expected):
    assert expected in _triples(sentence)


def test_definiens_tail_is_kept_like_the_proper_noun_branch():
    triples = _triples("Il quadrato è un rettangolo con i lati uguali.")
    assert [(s, p) for s, p, _ in triples] == [("quadrato", "is_a")]
    assert triples[0][2].startswith("rettangolo")


@pytest.mark.parametrize("sentence", [
    "La geometria è una branca della matematica.",
    "La Geometria è una branca della matematica.",
    "La geometria è un ramo della matematica.",
])
def test_branch_of_a_discipline_is_part_of(sentence):
    triples = _triples(sentence)
    assert (triples[0][1], triples[0][2]) == ("part_of", "matematica")
    assert triples[0][0].lower() == "geometria"


@pytest.mark.parametrize("sentence", [
    "Il problema è grave.",                      # adjective, no quantifier
    "Il libro che ho letto è un romanzo.",       # relative clause subject
    "Il triangolo non è un cerchio.",            # negation
    "Forse il triangolo è un poligono.",         # hedged
    "Il triangolo è un poligono?",               # question
    "Cos'è un triangolo?",                       # question
    "Il libro è sul tavolo.",                    # locative, not a class
])
def test_non_definitions_stay_unread(sentence):
    assert not any(p in ("is_a", "part_of") for _, p, _ in _triples(sentence))


@pytest.mark.parametrize("sentence,expected", [
    ("Socrate è un uomo.", ("Socrate", "is_a", "uomo")),
    ("Il Sole è una stella.", ("Sole", "is_a", "stella")),
])
def test_proper_noun_branch_unchanged(sentence, expected):
    assert expected in _triples(sentence)
