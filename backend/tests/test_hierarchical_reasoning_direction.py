"""Hierarchical reasoning must keep the stored edge's direction.

Measured defect: with the edge ``Norvalia part_of Europa`` and Europa as the
retrieved node, the hierarchical inference concluded ``Europa part_of
Norvalia`` — the relation was printed seed-node -> other node, ignoring which
endpoint is the edge source. "Perché Norvalia fa parte di Europa?" was then
answered with the inverse relation.

Direction belongs to the edge, not to the node the retrieval happened to pick.
"""

import numpy as np

from core.reasoning_engine import ReasoningEngine


class _Node:
    def __init__(self, nid, label, node_type="concept", confidence=0.6):
        self.id = nid
        self.label = label
        self.node_type = node_type
        self.confidence = confidence
        self.embedding = np.zeros(384)


class _Edge:
    def __init__(self, source_id, target_id, relation_type, category, confidence=0.7):
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = relation_type
        self.category = category
        self.confidence = confidence
        self.weight = 1.0


class _KG:
    def __init__(self, nodes, edges, search_order):
        self.nodes = {n.id: n for n in nodes}
        self._by_id = edges
        self._search_order = search_order

    def search(self, emb, top_k=8):
        return [self.nodes[nid] for nid in self._search_order]

    def get_edges(self, nid):
        return [e for e in self._by_id if e.source_id == nid or e.target_id == nid]


def _engine():
    return ReasoningEngine(embed_fn=lambda q: np.zeros(384))


def _conclusions(inferences):
    return [i.conclusion for i in inferences]


def test_hierarchical_inference_keeps_direction_when_seed_is_the_target():
    norvalia = _Node("n", "Norvalia")
    europa = _Node("e", "Europa")
    edge = _Edge("n", "e", "part_of", "hierarchical")
    kg = _KG([norvalia, europa], [edge], search_order=["e"])

    inferences = _engine()._hierarchical_reasoning("Norvalia Europa", kg, np.zeros(384))

    assert _conclusions(inferences) == ["Norvalia part_of Europa"]


def test_hierarchical_inference_keeps_direction_when_seed_is_the_source():
    norvalia = _Node("n", "Norvalia")
    europa = _Node("e", "Europa")
    edge = _Edge("n", "e", "part_of", "hierarchical")
    kg = _KG([norvalia, europa], [edge], search_order=["n"])

    inferences = _engine()._hierarchical_reasoning("Norvalia Europa", kg, np.zeros(384))

    assert _conclusions(inferences) == ["Norvalia part_of Europa"]


def test_meronymic_inference_keeps_direction():
    farfalla = _Node("f", "Farfalla")
    uccello = _Node("o", "Uccello")
    edge = _Edge("f", "o", "evolves_into", "meronymic")
    kg = _KG([farfalla, uccello], [edge], search_order=["o"])

    inferences = _engine()._hierarchical_reasoning("farfalla uccello", kg, np.zeros(384))

    assert _conclusions(inferences) == ["Farfalla evolves_into Uccello"]
