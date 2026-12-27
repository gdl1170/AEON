"""A sentence that does not assert a fact must not produce one.

Measured on the public pipeline: "Forse la Terra è piatta." was validated and
/ask answered "Sì: Terra è piatta". "ha chiuso il 2024" became a possession and
"Python non usa Linux" became ``Python uses Linux``.
"""
import pytest

from core.knowledge_extraction import _frame_ready_text, extract_knowledge


def triples(sentence):
    result = extract_knowledge(sentence, source="file:probe")
    return {(r.subject, r.predicate, r.object) for r in result.relations}


@pytest.mark.parametrize(
    "sentence",
    [
        "Forse la Terra è piatta.",
        "Probabilmente Vantoria è una città.",
        "Si dice che Zorbia è una nazione.",
        "Secondo alcuni Marte è abitato.",
        "Pare che Zorbia sia una nazione.",
        "Dicono che Zorbia è una nazione.",
        "Marte potrebbe essere abitato.",
        "Zorbia sarebbe una nazione.",
        "Maybe Paris is a city.",
        "Se Python è un linguaggio, allora funziona.",
        "Python non usa Linux.",
        "Python non è un linguaggio.",
    ],
)
def test_non_assertive_sentence_gives_no_relation(sentence):
    assert triples(sentence) == set()


def test_hedge_also_stops_the_frame_tables():
    assert _frame_ready_text("Forse Parigi si trova in Francia.") == ""
    assert _frame_ready_text("Parigi si trova in Francia.")


@pytest.mark.parametrize(
    "sentence,expected",
    [
        ("Vantoria è una città.", ("Vantoria", "is_a", "città")),
        ("Mercurio è il secondo pianeta.", ("Mercurio", "is_a", "secondo pianeta")),
        ("Python usa Linux.", ("Python", "uses", "Linux")),
        ("Il triangolo ha tre lati.", ("triangolo", "has", "tre lati")),
        ("Il telefono ha un motore.", ("telefono", "has", "motore")),
    ],
)
def test_plain_assertions_are_kept(sentence, expected):
    assert expected in triples(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "L'azienda ha chiuso il 2024 con ricavi per 12 milioni di euro.",
        "Il CEO Mario Rossi ha annunciato l'apertura di una sede a Milano.",
        "Google ha sviluppato Kubernetes.",
        "Le aziende hanno ottenuto i fondi.",
    ],
)
def test_auxiliary_is_not_possession(sentence):
    assert not any(pred == "has" for _, pred, _ in triples(sentence))
