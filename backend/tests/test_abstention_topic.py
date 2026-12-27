"""An abstention names the topic the question asked about, not a fragment of it."""
import pytest

from core.cognitive_router import _abstention_topic


@pytest.mark.parametrize("query, entities, expected", [
    ("Perché Ultimate Raspberry usa Linux?", ["Ultimate", "Raspberry", "Linux"], "Ultimate Raspberry"),
    ("come funziona la fotosintesi?", ["funziona", "fotosintesi"], "fotosintesi"),
    ("cos'è sdfghjkl", ["sdfghjkl"], "sdfghjkl"),
    ("chi è Andrea Camilleri?", ["Andrea Camilleri"], "Andrea Camilleri"),
])
def test_topic(query, entities, expected):
    assert _abstention_topic(query, entities, []) == expected


def test_only_question_words_give_no_topic():
    assert _abstention_topic("come funziona?", ["funziona", "come"], []) == ""
