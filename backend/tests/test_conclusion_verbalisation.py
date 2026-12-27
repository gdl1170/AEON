"""An answer must not print an internal predicate identifier.

Measured defect: "Perché Norvalia fa parte di Europa?" was answered with the
literal string ``Norvalia part_of Europa`` — the symbolic triple the reasoning
engine uses internally leaked into the user-facing answer. The verbaliser
already knows how to say ``part_of`` in Italian ("fa parte di"); the answer
builder simply never asked it.

The symbolic form stays available internally (relevance checks, traces); only
the text returned as an answer is verbalised.
"""

from core.relation_verbalizer import verbalize_conclusion


def test_part_of_conclusion_is_verbalised():
    assert verbalize_conclusion("Norvalia part_of Europa") == \
        "Norvalia fa parte di Europa"


def test_capital_conclusion_is_verbalised():
    assert verbalize_conclusion("Tirsenna capital_of Norvalia") == \
        "Tirsenna è la capitale di Norvalia"


def test_created_conclusion_is_verbalised():
    assert verbalize_conclusion("Ilaria Montebruno created ponte di Arven") == \
        "Ilaria Montebruno ha creato ponte di Arven"


def test_unknown_predicate_is_left_untouched():
    text = "Possibile spiegazione: 'x' potrebbe coinvolgere Y (via causes)"
    assert verbalize_conclusion(text) == text


def test_prose_without_a_triple_is_left_untouched():
    text = "La capitale di Norvalia è Tirsenna"
    assert verbalize_conclusion(text) == text
