"""A question is about its named subject, not the category it asks for.

Pipeline probe 2026-11-07: "In che linguaggio è scritto il Quorbit?" and
"Il Quorbit è il linguaggio più veloce?" answered about the unrelated node
"linguaggio": on a tie of span length the longer label won.
"""
import pytest

from core.knowledge_intent_classifier import resolve_question_entity
from tests.test_rc10_faseb_question_entity import _FakeKG, _Node


def _kg(*labels):
    return _FakeKG([_Node(str(i), lab) for i, lab in enumerate(labels, start=1)])


@pytest.mark.parametrize("question, expected", [
    ("In che linguaggio è scritto il Quorbit?", "Quorbit"),
    ("Il Quorbit è il linguaggio più veloce?", "Quorbit"),
    ("Quale città attraversa il Velmoro?", "Velmoro"),
    ("Che fiume attraversa Corvalla?", "Corvalla"),
])
def test_the_named_subject_wins_over_a_common_noun(question, expected):
    assert resolve_question_entity(question, _kg("linguaggio", "città", "fiume", "Quorbit",
                                                 "Velmoro", "Corvalla")) == expected


def test_the_asked_category_alone_is_not_a_topic():
    assert resolve_question_entity("In che linguaggio è scritto?", _kg("linguaggio")) == ""


def test_a_common_noun_still_resolves_when_it_is_the_subject():
    assert resolve_question_entity("La fotosintesi produce ossigeno?",
                                   _kg("fotosintesi", "ossigeno")) == "fotosintesi"


def test_a_longer_span_still_wins():
    assert resolve_question_entity("Dove si trova il ponte Sirano?",
                                   _kg("Sirano", "ponte Sirano")) == "ponte Sirano"
