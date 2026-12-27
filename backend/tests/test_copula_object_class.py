"""The extractor must not attach a class to an entity that only modifies a phrase.

Measured on the canonical: "Python è il linguaggio principale per programmare
Ultimate Raspberry" produced ``Python is_a Ultimate Raspberry``.
"""
import pytest

from core.knowledge_extraction import _label_is_a_modifier, extract_knowledge


def triples(sentence):
    result = extract_knowledge(sentence, source="file:probe")
    return {(r.subject, r.predicate, r.object) for r in result.relations}


@pytest.mark.parametrize(
    "sentence,expected",
    [
        ("Python è il linguaggio principale per programmare Ultimate Raspberry.",
         ("Python", "is_a", "linguaggio principale")),
        ("Java è il linguaggio più usato per sviluppare applicazioni Android.",
         ("Java", "is_a", "linguaggio più usato")),
        ("Rust è uno strumento utile per scrivere software sicuro.",
         ("Rust", "is_a", "strumento utile")),
    ],
)
def test_purpose_clause_does_not_become_the_class(sentence, expected):
    assert expected in triples(sentence)


@pytest.mark.parametrize(
    "sentence,wrong",
    [
        ("Python è il linguaggio principale per programmare Ultimate Raspberry.",
         ("Python", "is_a", "Ultimate Raspberry")),
        ("Java è il linguaggio più usato per sviluppare applicazioni Android.",
         ("Java", "is_a", "Android")),
    ],
)
def test_the_false_fact_is_gone(sentence, wrong):
    assert wrong not in triples(sentence)


@pytest.mark.parametrize(
    "sentence,expected",
    [
        ("Il Nettario è lo stesso prodotto del Miele.", ("Nettario", "same_as", "Miele")),
        ("Il modulo Alfa è lo stesso strumento dell'Omega.", ("modulo Alfa", "same_as", "Omega")),
    ],
)
def test_identity_frame_accepts_contracted_genitives(sentence, expected):
    found = triples(sentence)
    assert expected in found
    assert not any(pred == "is_a" for _, pred, _ in found)


def test_participial_predicate_is_not_a_class():
    found = triples("Il Duomo di Firenze è dedicato a Santa Maria del Fiore.")
    assert not any(pred == "is_a" for _, pred, _ in found)


def test_implementation_language_is_not_a_class():
    found = triples("Quantinia è implementato nel linguaggio di programmazione Python.")
    assert ("Quantinia", "implemented_in", "Python") in found
    assert not any(pred == "is_a" for _, pred, _ in found)


def test_genitive_class_keeps_its_head_noun():
    found = triples("La Scala è un teatro di Milano.")
    assert ("Scala", "is_a", "Milano") not in found
    assert ("Scala", "is_a", "teatro di Milano") in found


@pytest.mark.parametrize(
    "sentence,expected",
    [
        ("Ultimate Raspberry è un piccolo computer a scheda singola.",
         ("Ultimate Raspberry", "is_a", "piccolo computer a scheda singola")),
        ("Roma è la capitale d'Italia.", ("Roma", "capital_of", "Italia")),
        ("La batteria del telefono è composta da litio.",
         ("batteria del telefono", "composed_of", "litio")),
        ("AEON è basato su Python.", ("AEON", "based_on", "Python")),
    ],
)
def test_ordinary_sentences_are_unchanged(sentence, expected):
    assert expected in triples(sentence)


@pytest.mark.parametrize(
    "phrase,label,expected",
    [
        ("motore di google", "google", True),
        ("edificio storico di venezia", "venezia", True),
        ("linguaggio di programmazione python", "python", False),
        ("a milano", "milano", False),
        ("altro linguaggio di programmazione", "linguaggio di programmazione", False),
        ("google", "google", False),
    ],
)
def test_modifier_detection(phrase, label, expected):
    assert _label_is_a_modifier(phrase, label) is expected
