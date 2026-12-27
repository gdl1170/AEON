"""Hypothesis chains must ignore edges that reference absent nodes.

A partially built evidence graph can carry an edge whose endpoint node is not
in ``nodes`` (e.g. a chain assembled while evidence was pruned). The chain
builder must skip such a chain instead of raising on ``None.content``.
"""

from core.cognitive.evidence_graph import EvidenceEdge, EvidenceGraph, EvidenceNode
from core.cognitive.hypothesis_engine import HypothesisEngine


def _node(node_id: str, content: str) -> EvidenceNode:
    return EvidenceNode(
        id=node_id,
        content=content,
        source_type="test",
        source_origin="test",
        confidence=0.9,
        relevance=0.9,
        weight=1.0,
        timestamp=0.0,
    )


def test_find_chains_skips_edges_with_a_missing_endpoint():
    graph = EvidenceGraph(
        nodes=[_node("a", "Alpha"), _node("c", "Gamma")],
        edges=[
            EvidenceEdge("a", "ghost", "supports", 0.9, "missing mid"),
            EvidenceEdge("ghost", "c", "supports", 0.9, "missing mid"),
        ],
    )
    assert HypothesisEngine().generate(graph) == []


def test_find_chains_still_builds_a_valid_supports_chain():
    graph = EvidenceGraph(
        nodes=[_node("a", "Alpha"), _node("b", "Beta"), _node("c", "Gamma")],
        edges=[
            EvidenceEdge("a", "b", "supports", 0.9, "ok"),
            EvidenceEdge("b", "c", "supports", 0.9, "ok"),
        ],
    )
    hypotheses = HypothesisEngine().generate(graph)
    assert any(h.metadata.get("chain_type") == "transitive_support" for h in hypotheses)
    assert any("Alpha" in h.statement and "Gamma" in h.statement for h in hypotheses)
