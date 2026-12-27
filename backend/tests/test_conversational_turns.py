"""Everyday chat turns, slash commands and unrelated near-misses."""
import pytest

from core.cognitive_router import _topic_near_query
from core.conversational_turns import (
    ACK,
    CAPABILITIES,
    EMPTY,
    FAREWELL,
    GREETING,
    HELP,
    IDENTITY,
    INTRODUCTION,
    REFLECT_QUERY,
    REWRITE,
    SELF_KINDS,
    TEACH,
    THANKS,
    WELLBEING,
    classify_turn,
    compose_reply,
)


@pytest.mark.parametrize("text,kind,language", [
    ("ciao", GREETING, "it"), ("Buongiorno!", GREETING, "it"), ("hello", GREETING, "en"),
    ("grazie mille", THANKS, "it"), ("thanks", THANKS, "en"),
    ("arrivederci", FAREWELL, "it"), ("ok", ACK, "it"),
    ("chi sei?", IDENTITY, "it"), ("who are you?", IDENTITY, "en"),
    ("come stai?", WELLBEING, "it"), ("Ciao, come stai?", WELLBEING, "it"),
    ("how are you", WELLBEING, "en"), ("cosa sai fare?", CAPABILITIES, "it"),
    ("aiuto", HELP, "it"),
])
def test_whole_message_turns(text, kind, language):
    turn = classify_turn(text)
    assert (turn.kind, turn.language) == (kind, language)


@pytest.mark.parametrize("text", [
    "cos'è il Python?", "ciao è una parola italiana?", "chi sei stato a scrivere Dante?",
    "Python", "Il cane è un animale.", "come stai facendo il calcolo?", "grazie a chi esiste Linux?",
    "ciao Python", "cosa sai di Roma?", "cosa hai appreso?",
])
def test_anything_else_stays_in_the_knowledge_pipeline(text):
    assert classify_turn(text) is None


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_empty_message(text):
    assert classify_turn(text).kind == EMPTY


def test_commands():
    assert classify_turn("/reflect") .kind == REWRITE
    assert classify_turn("/reflect").argument == REFLECT_QUERY
    explain = classify_turn("/explain il Python")
    assert (explain.kind, explain.argument) == (REWRITE, "cos'è il Python?")
    assert classify_turn("/explain").kind == HELP
    assert classify_turn("/help").kind == HELP
    assert classify_turn("/teach Il cane è un animale").kind == TEACH


def test_teach_never_claims_to_have_learned():
    text = compose_reply(classify_turn("/teach X è Y"))
    assert "Non imparo" in text
    assert "ho imparato" not in text.casefold()


def test_introduction_keeps_the_name_only():
    turn = classify_turn("mi chiamo Marco")
    assert (turn.kind, turn.argument) == (INTRODUCTION, "Marco")
    assert classify_turn("mi chiamo marco e sono qui") is None


def test_self_turns_report_live_counts():
    for text in ("chi sei?", "come stai?"):
        reply = compose_reply(classify_turn(text), nodes=12, edges=7)
        assert "12 concetti" in reply and "7 relazioni" in reply


def test_self_kinds_keep_the_certified_mode():
    assert SELF_KINDS == {IDENTITY, WELLBEING, CAPABILITIES, "clock", "inventory"}


def test_replies_are_deterministic():
    turn = classify_turn("chi sei?")
    assert compose_reply(turn, 1, 2) == compose_reply(turn, 1, 2)


@pytest.mark.parametrize("topic,query,near", [
    ("Python", "cos'è il Pyton?", True),
    ("Marco Del Corona", "cos'è Marco Corona?", True),
    ("vitamine", "qual è il senso della vita?", False),
    ("Ciò che oggi si sta affermando", "oggi piove", False),
    ("decode rejects every token whose header", "who are you?", False),
    ("Marco Del Corona", "chi è Mario Rossi?", False),
])
def test_near_miss_needs_the_query_to_spell_the_topic(topic, query, near):
    assert _topic_near_query(topic, query) is near


@pytest.mark.parametrize("text", ["che ore sono?", "Che giorno è oggi?", "what time is it?"])
def test_the_clock_is_read_not_remembered(text):
    from datetime import datetime

    from core import conversational_turns as ct

    turn = ct.classify_turn(text)
    assert turn.kind == ct.CLOCK and turn.kind in ct.SELF_KINDS
    assert str(datetime.now().year) in ct.compose_reply(turn)


def test_known_instances_are_listed_only_when_a_source_states_them():
    from types import SimpleNamespace

    from core import conversational_turns as ct
    from core.enhanced_knowledge_graph import GraphEdge, GraphNode

    def edge(a, b, evidence, rules=("validated:x",)):
        return GraphEdge(id=a, source_id=a, target_id=b, relation_type="is_a", category="",
                         weight=1.0, evidence=[evidence], rules=list(rules))

    labels = {"p": "Python", "j": "Java", "r": "Roma", "c": "linguaggio di programmazione"}
    kg = SimpleNamespace(
        nodes={k: GraphNode(id=k, label=v, node_type="concept", embedding=[]) for k, v in labels.items()},
        edges=[edge("p", "c", "Python è un linguaggio di programmazione."),
               edge("j", "c", "I corsi su Java sono molti.")])
    assert ct.classify_turn("Quali linguaggi di programmazione conosci?").kind == ct.INVENTORY
    assert ct.known_instances(kg, "linguaggi di programmazione") == ["Python"]
    assert ct.inventory_reply(kg, "fiumi").startswith("Non lo so")
    assert ct.classify_turn("quali concetti conosci?") is None
