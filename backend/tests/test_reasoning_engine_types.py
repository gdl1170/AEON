"""Tests for the newly-implemented ReasoningEngine reasoning types.

Verifies the previously-dead ReasoningType branches (abductive, hierarchical,
counterfactual) now produce inferences when graph evidence is available,
matching the conventions of the existing deductive/inductive/analogical/causal
branches.
"""

import numpy as np
import pytest

from core.reasoning_engine import ReasoningEngine, ReasoningType


class _Node:
    def __init__(self, nid, label, node_type="concept", confidence=0.6):
        self.id = nid
        self.label = label
        self.node_type = node_type
        self.confidence = confidence
        self.embedding = np.random.rand(384)


class _Edge:
    def __init__(self, source_id, target_id, relation_type, category,
                 confidence, weight=1.0):
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = relation_type
        self.category = category
        self.confidence = confidence
        self.weight = weight


class _MockKG:
    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def search(self, emb, top_k=8):
        return list(self.nodes.values())[:top_k]

    def get_edges(self, nid):
        return self.edges.get(nid, [])


@pytest.fixture
def engine():
    return ReasoningEngine(embed_fn=lambda q: np.random.rand(384))


@pytest.fixture
def kg():
    g = _MockKG()
    _farfalla = g.nodes.setdefault("f", _Node("f", "Farfalla"))
    _uccello = g.nodes.setdefault("o", _Node("o", "Uccello"))
    _animale = g.nodes.setdefault("p", _Node("p", "Animale"))
    _pioggia = g.nodes.setdefault("c", _Node("c", "Pioggia"))
    g.nodes.setdefault("n", _Node("n", "Nube"))
    g.edges["f"] = [_Edge("f", "o", "evolves_into", "meronymic", 0.7)]
    g.edges["o"] = [_Edge("o", "p", "is_a", "hierarchical", 0.8)]
    g.edges["p"] = [_Edge("p", "c", "causes", "causal", 0.65)]
    g.edges["c"] = [_Edge("n", "c", "causes", "causal", 0.75)]
    return g


def _types(trace):
    return set(i.reasoning_type for i in trace.inferences)


class TestAbductiveReasoning:

    def test_produces_abductive_inference(self, engine, kg):
        # Pioggia has an incoming causal edge (caused_by), giving an abduction
        # candidate cause for queries surfacing Pioggia.
        trace = engine.reason("spiegazione pioggia", knowledge_graph=kg)
        assert ReasoningType.ABDUCTIVE.value in _types(trace)

    def test_abductive_confidence_is_speculative(self, engine, kg):
        trace = engine.reason("spiegazione pioggia", knowledge_graph=kg)
        abd = [i for i in trace.inferences
               if i.reasoning_type == ReasoningType.ABDUCTIVE.value]
        assert abd
        for i in abd:
            assert i.justification_level == "speculative"
            assert 0.0 < i.confidence < 1.0

    def test_abductive_conclusion_mentions_cause(self, engine, kg):
        trace = engine.reason("pioggia", knowledge_graph=kg)
        abd = [i for i in trace.inferences
               if i.reasoning_type == ReasoningType.ABDUCTIVE.value]
        assert abd
        assert any("Nube" in i.conclusion for i in abd)


class TestHierarchicalReasoning:

    def test_produces_hierarchical_inference(self, engine, kg):
        trace = engine.reason("uccello animale", knowledge_graph=kg)
        assert ReasoningType.HIERARCHICAL.value in _types(trace)

    def test_hierarchical_uses_isa_relation(self, engine, kg):
        trace = engine.reason("uccello animale", knowledge_graph=kg)
        hier = [i for i in trace.inferences
                if i.reasoning_type == ReasoningType.HIERARCHICAL.value]
        assert any("is_a" in i.explanation for i in hier)

    def test_hierarchical_requires_evidence(self, engine):
        empty = _MockKG()
        trace = engine.reason("nothing here", knowledge_graph=empty)
        assert ReasoningType.HIERARCHICAL.value not in _types(trace)


class TestCounterfactualReasoning:

    def test_produces_counterfactual_inference(self, engine, kg):
        trace = engine.reason("pioggia effetto", knowledge_graph=kg)
        assert ReasoningType.COUNTERFACTUAL.value in _types(trace)

    def test_counterfactual_is_speculative(self, engine, kg):
        trace = engine.reason("pioggia effetto", knowledge_graph=kg)
        cf = [i for i in trace.inferences
              if i.reasoning_type == ReasoningType.COUNTERFACTUAL.value]
        assert cf
        for i in cf:
            assert i.justification_level == "speculative"

    def test_counterfactual_only_with_causal_edges(self, engine):
        g = _MockKG()
        g.nodes.setdefault("a", _Node("a", "A"))
        g.nodes.setdefault("b", _Node("b", "B"))
        g.edges["a"] = [_Edge("a", "b", "associated_with", "associative", 0.7)]
        trace = engine.reason("a b", knowledge_graph=g)
        assert ReasoningType.COUNTERFACTUAL.value not in _types(trace)


class TestAllTypesWired:

    def test_statistics_include_new_types(self, engine, kg):
        engine.reason("pioggia uccello animale", knowledge_graph=kg)
        stats = engine.get_statistics()
        registered = set(stats["reasoning_types"])
        assert ReasoningType.ABDUCTIVE.value in registered
        assert ReasoningType.HIERARCHICAL.value in registered
        assert ReasoningType.COUNTERFACTUAL.value in registered

    def test_trace_contains_inference_metadata(self, engine, kg):
        trace = engine.reason("pioggia", knowledge_graph=kg)
        for inf in trace.inferences:
            assert inf.reasoning_type
            assert inf.premises
            assert inf.source_ids
            assert inf.explanation


class TestReasoningTraceConfidenceAlias:

    def test_confidence_aliases_overall_confidence(self):
        from core.reasoning_engine import Inference, ReasoningTrace
        inf = Inference(id="i", conclusion="c", reasoning_type="deductive",
                        premises=[], confidence=0.65,
                        justification_level="intermediate", source_ids=[])
        trace = ReasoningTrace(id="t", query="q", inferences=[inf],
                               final_conclusion="c", overall_confidence=0.65,
                               inference_available=True)
        assert trace.confidence == trace.overall_confidence == 0.65
