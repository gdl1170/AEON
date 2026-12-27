"""A capitalised proper name may open with an adjective listed as noise.

"Nuova Delhi", "Nuova Zelanda" and "Nuovo Messico" were refused by the
concept gate: "nuova"/"nuovo" are in ``_NOISE_TOKENS``, so the first-token
stopword rule scored semantic stability 0.1 (cluster
``noise-token-proper-name``).

The exemption is behind ``AEON_PROPER_NAME_ADJECTIVE_EXEMPT`` (default OFF).
It applies only when the first token is one of the adjectives and EVERY token
of the label is capitalised; articles, prepositions and lowercase phrases
("nuova versione", "Nuova versione") stay refused.
"""
import pytest

from core.concept_validation_layer import ConceptValidationLayer
from core.knowledge_extraction import extract_knowledge

FLAG = "AEON_PROPER_NAME_ADJECTIVE_EXEMPT"


def _triples(text):
    return [(r.subject, r.predicate, r.object)
            for r in extract_knowledge(text).relations]


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)


@pytest.mark.parametrize("name", ["Nuova Delhi", "Nuova Zelanda", "Nuovo Messico"])
def test_flag_on_keeps_proper_names_opening_with_nuova(flag_on, name):
    assert ConceptValidationLayer().validate(name)["accepted"] is True


def test_flag_on_extracts_the_capital_of_india(flag_on):
    assert _triples("La capitale dell'India è Nuova Delhi.") == [
        ("Nuova Delhi", "capital_of", "India")]


@pytest.mark.parametrize("name", ["Nuova Delhi", "Nuova Zelanda"])
def test_flag_off_is_unchanged(flag_off, name):
    assert ConceptValidationLayer().validate(name)["accepted"] is False


@pytest.mark.parametrize("label", [
    "nuova versione",     # lowercase phrase
    "Nuova versione",     # second token not capitalised
    "Nuova",              # the adjective alone
    "La Spezia",          # article: not an adjective, out of scope
    "Della Rete",         # preposition
])
def test_flag_on_still_refuses_noise(flag_on, label):
    assert ConceptValidationLayer().validate(label)["accepted"] is False


@pytest.mark.parametrize("value", ["", "0", "no", "off", "2", "maybe"])
def test_unrecognised_values_leave_the_flag_off(monkeypatch, value):
    monkeypatch.setenv(FLAG, value)
    assert ConceptValidationLayer().validate("Nuova Delhi")["accepted"] is False
