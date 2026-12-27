"""A yes/no question is about the name it opens with (2026-12-04).

"Il Velmora attraversa Tirsenna?" was resolved to Tirsenna because the
longer label won; the answer then described the wrong concept.
"""
from core.knowledge_intent_classifier import resolve_question_entity
from tests.test_rc10_faseb_question_entity import _FakeKG, _Node


def _kg(*labels):
    return _FakeKG([_Node(str(i), lab) for i, lab in enumerate(labels, 1)])


def test_polar_question_resolves_to_its_first_name():
    assert resolve_question_entity("Il Velmora attraversa Tirsenna?",
                                   _kg("Velmora", "Tirsenna")) == "Velmora"


def test_proper_name_still_beats_an_earlier_common_noun():
    assert resolve_question_entity("La capitale della Norvalia è Tirsenna?",
                                   _kg("capitale", "Norvalia", "Tirsenna")) == "Norvalia"


def test_wh_question_is_unchanged():
    assert resolve_question_entity("Qual è la capitale della Norvalia?",
                                   _kg("Norvalia")) == "Norvalia"
