"""A "possible explanation" names a stated cause of what the question asks about.

"Perché il cielo è blu?" was answered "Possibile spiegazione: ... Proprietà di un
verbo (via requires)": the nearest node by embedding, over a non-causal edge, with
the question quoted so that the relevance check always passed (2026-12-22).
"""
from types import SimpleNamespace

import numpy as np
import pytest

from core.cognitive.abstention import prefer_nominal_topic
from core.reasoning_engine import ReasoningEngine, ReasoningType


class _KG:
    def __init__(self, source, predicate, target, evidence=()):
        self.nodes = {i: SimpleNamespace(id=i, label=label, node_type="concept", confidence=0.8,
                                         embedding=np.ones(8), sources=[])
                      for i, label in (("a", source), ("b", target))}
        self.edges = [SimpleNamespace(source_id="a", target_id="b", relation_type=predicate,
                                      category="causal", confidence=0.8, weight=1.0,
                                      evidence=list(evidence))]

    def search(self, emb, top_k=8):
        return list(self.nodes.values())

    def get_edges(self, nid):
        return [e for e in self.edges if nid in (e.source_id, e.target_id)]


def _explanations(kg, query):
    trace = ReasoningEngine(embed_fn=lambda q: np.ones(8)).reason(query, knowledge_graph=kg)
    return [i.conclusion for i in trace.inferences
            if i.reasoning_type == ReasoningType.ABDUCTIVE.value]


@pytest.mark.parametrize("query", [
    "Perché il cielo è blu?", "Perché le foglie sono verdi?", "Perché Socrate è mortale?"])
def test_a_concept_the_question_does_not_name_explains_nothing(query):
    assert _explanations(_KG("nuvola", "causes", "pioggia"), query) == []


@pytest.mark.parametrize("predicate", ["requires", "uses", "is_a", "associated_with"])
def test_a_non_causal_edge_is_not_an_explanation(predicate):
    kg = _KG("Proprietà di un verbo", predicate, "complemento oggetto")
    assert _explanations(kg, "Perché esiste il complemento oggetto?") == []


@pytest.mark.parametrize("kg", [
    _KG("nuvola", "causes", "pioggia"),
    _KG("pioggia", "caused_by", "nuvola"),
])
def test_a_stated_cause_is_offered_without_quoting_the_question(kg):
    assert _explanations(kg, "Perché cade la pioggia?") == [
        "Possibile spiegazione: pioggia potrebbe dipendere da nuvola"]


def test_a_misread_cause_is_not_offered():
    kg = _KG("nuvola", "causes", "pioggia", ["La nuvola copre la città."])
    assert _explanations(kg, "Perché cade la pioggia?") == []


@pytest.mark.parametrize("query,terms,topic", [
    ("Perché le foglie sono verdi?", ["foglie", "sono", "verdi"], "foglie"),
    ("Perché i gatti dormono tanto?", ["gatti", "dormono", "tanto"], "gatti"),
    ("Come funziona il sistema umano?", ["sistema", "umano"], "sistema umano"),
])
def test_the_abstention_names_the_noun_not_its_verb(query, terms, topic):
    assert prefer_nominal_topic(terms, terms, query)[0] == topic
