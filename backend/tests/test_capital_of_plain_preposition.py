"""A capital claim works with the plain preposition ``di``.

Measured defect: "Tirsenna è la capitale di Norvalia" produced no relation, so
the fact never reached the Knowledge Graph and "Qual è la capitale di
Norvalia?" answered that the graph did not contain it. The mirror word order
("La capitale di Norvalia è Tirsenna") worked, and so did "Madrid è la capitale
della Spagna": the subject-first frame accepted only ARTICULATED prepositions
(della/dello/...) and never the bare "di". On an invented city name that is the
only preposition a source uses.

One fact, one representation: both word orders must emit
``capital_of(holder, place)``.
"""

import pytest

from core.knowledge_extraction import extract_knowledge


def _triples(text):
    return [(r.subject, r.predicate, r.object)
            for r in extract_knowledge(text).relations]


@pytest.mark.parametrize(
    "sentence, expected",
    [
        # Subject first + plain "di": the measured failure.
        ("Tirsenna è la capitale di Norvalia",
         ("Tirsenna", "capital_of", "Norvalia")),
        ("Tirsenna è il capoluogo di Norvalia",
         ("Tirsenna", "capital_of", "Norvalia")),
        # Definite description + plain "di" (already worked, kept as a guard).
        ("La capitale di Norvalia è Tirsenna",
         ("Tirsenna", "capital_of", "Norvalia")),
        ("Il capoluogo di Norvalia è Tirsenna",
         ("Tirsenna", "capital_of", "Norvalia")),
        # Articulated and elided forms must keep working.
        ("Madrid è la capitale della Spagna",
         ("Madrid", "capital_of", "Spagna")),
        ("Torino è il capoluogo del Piemonte",
         ("Torino", "capital_of", "Piemonte")),
        ("Parigi è la capitale dell'Italia",
         ("Parigi", "capital_of", "Italia")),
    ],
)
def test_capital_of_accepts_every_italian_preposition(sentence, expected):
    assert expected in _triples(sentence)


def test_negated_capital_claim_asserts_nothing():
    assert _triples("Tirsenna non è la capitale di Norvalia") == []
