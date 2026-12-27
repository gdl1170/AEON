"""Temporal stability scoring must not raise on evidence spread over time.

``InferenceQualityScorer._score_temporal_stability`` called ``time.time()``
without importing ``time``. With two or more evidence nodes at least one
second apart it raised ``NameError``; ``CognitiveRouter`` catches the error
around ``CognitiveResponseBuilder.build`` and logs it at DEBUG, so the whole
cognitive synthesis of that answer was dropped without a visible trace.
"""
import time

from core.cognitive.evidence_graph import EvidenceGraph, EvidenceNode
from core.cognitive.inference_quality import InferenceQualityScorer


def _node(i, ts):
    return EvidenceNode(id=f"n{i}", content=f"fatto {i}", source_type="kg",
                        source_origin="file:x", confidence=0.8, relevance=0.7,
                        weight=1.0, timestamp=ts)


def test_spread_evidence_is_scored_not_raised():
    now = time.time()
    nodes = [_node(0, now - 7200), _node(1, now)]
    score = InferenceQualityScorer._score_temporal_stability(nodes)
    # spread 2 h -> 1 / (1 + 2) = 0.333; recency 0 days -> no age penalty
    assert abs(score - 1.0 / 3.0) < 0.01


def test_old_evidence_is_penalised_by_age():
    now = time.time()
    recent = InferenceQualityScorer._score_temporal_stability([_node(0, now - 10), _node(1, now)])
    old = InferenceQualityScorer._score_temporal_stability(
        [_node(0, now - 10 * 86400 - 10), _node(1, now - 10 * 86400)])
    assert old < recent


def test_score_conclusion_completes_on_a_spread_graph():
    now = time.time()
    graph = EvidenceGraph(nodes=[_node(0, now - 60), _node(1, now), _node(2, now - 3600)])
    q = InferenceQualityScorer().score_conclusion(graph=graph, inference_count=1,
                                                   neuron_agreement=0.5)
    assert 0.01 <= q.overall <= 0.99


def test_unchanged_cases():
    now = time.time()
    assert InferenceQualityScorer._score_temporal_stability([_node(0, now)]) == 0.5
    assert InferenceQualityScorer._score_temporal_stability([_node(0, now), _node(1, now + 0.5)]) == 0.9
