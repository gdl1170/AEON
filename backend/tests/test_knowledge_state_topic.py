"""The knowledge-state abstention is titled by the question's topic.

Live probe 2026-11-07: "Stato della conoscenza su produce" for "Cosa produce
la fotosintesi?", "su posso", "su Andrea" for "chi è Andrea Camilleri?".
"""
import pytest

from core.cognitive_router import _abstention_topic
from core.knowledge_explanation import _topic_first, build_refusal_answer, detect_knowledge_state


@pytest.mark.parametrize("query, entities, expected", [
    ("Cosa produce la fotosintesi?", ["produce", "fotosintesi"], "fotosintesi"),
    ("chi è Andrea Camilleri?", ["Andrea", "Camilleri", "andrea", "camilleri"], "Andrea Camilleri"),
    ("Dove si trova l'Empire State Building?", ["Empire", "State", "Building", "trova", "l'empire"],
     "Empire State Building"),
    ("come attaccare un bottone?", ["attaccare", "bottone"], "bottone"),
    ("qual è il senso della vita?", ["senso", "vita"], "senso della vita"),
    ("La Luna è un satellite?", ["Luna", "luna", "satellite"], "Luna"),
    ("Qual è la capitale della Francia?", ["capitale", "Francia"], "capitale della Francia"),
    ("come funziona il cuore?", ["cuore"], "cuore"),
])
def test_the_topic_is_the_noun_phrase(query, entities, expected):
    assert _abstention_topic(query, entities, []) == expected


def test_a_verb_never_continues_a_name():
    assert _abstention_topic("Il cervello controlla il sangue?", ["cervello", "controlla", "sangue"], []) \
        in ("cervello", "sangue")


def test_without_a_noun_the_previous_rule_applies():
    assert _abstention_topic("cos'è sdfghjkl", ["sdfghjkl"], []) == "sdfghjkl"


def test_topic_made_of_concepts_leads():
    assert _topic_first(["produce", "fotosintesi"], "fotosintesi") == ["fotosintesi", "produce"]
    assert _topic_first(["Andrea", "Camilleri"], "Andrea Camilleri")[0] == "Andrea Camilleri"


def test_topic_not_made_of_concepts_is_ignored():
    assert _topic_first(["produce", "fotosintesi"], "Luna") == ["produce", "fotosintesi"]
    assert _topic_first(["produce"], "") == ["produce"]


def test_the_refusal_is_titled_by_the_topic():
    status = detect_knowledge_state(
        router_result={"entities": ["produce", "fotosintesi"], "abstention_topic": "fotosintesi"},
        concepts=["produce", "fotosintesi"])
    assert status.concepts[0] == "fotosintesi"
    assert "Stato della conoscenza su fotosintesi:" in build_refusal_answer(status, topic=status.concepts[0])


def test_counts_do_not_depend_on_the_topic():
    a = detect_knowledge_state(router_result={"entities": ["produce", "fotosintesi"]},
                               concepts=["produce", "fotosintesi"]).to_dict()
    b = detect_knowledge_state(router_result={"entities": ["produce", "fotosintesi"],
                                              "abstention_topic": "fotosintesi"},
                               concepts=["produce", "fotosintesi"]).to_dict()
    a.pop("concepts")
    b.pop("concepts")
    assert a == b
