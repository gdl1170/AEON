"""Every inference type must keep the edge's direction, not the seed's.

Measured defect: with the edge ``Norvalia part_of Europa`` and Europa as the
retrieved node, the hierarchical inference concluded ``Europa part_of
Norvalia``. The same shape lives in the deductive, two-hop and causal folds: they
print `<seed> <relation> <other>` and let the seed decide the direction.

Direction belongs to the edge. A future question must not be answered with the
inverse relation just because retrieval happened to return the other endpoint.
"""

import numpy as np

from core.reasoning_engine import ReasoningEngine


class _Node:
    def __init__(self, nid, label, node_type="concept", confidence=0.6):
        self.id = nid
        self.label = label
        self.name = label
        self.node_type = node_type
        self.confidence = confidence
        self.embedding = np.zeros(384)


class _Edge:
    def __init__(self, source_id, target_id, relation_type, category,
                 confidence=0.7):
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = relation_type
        self.category = category
        self.confidence = confidence
        self.weight = 1.0


class _KG:
    def __init__(self, nodes, edges, search_order):
        self.nodes = {n.id: n for n in nodes}
        self._edges = edges
        self._search_order = search_order

    def search(self, emb, top_k=8):
        return [self.nodes[nid] for nid in self._search_order]

    def get_edges(self, nid):
        return [e for e in self._edges
                if e.source_id == nid or e.target_id == nid]


class _Ontology(_KG):
    """Read-only ontology surface used by ``_deductive_reasoning``."""

    def get_relations(self, nid):
        return self.get_edges(nid)

    def get_node(self, nid):
        return self.nodes.get(nid)


def _engine():
    return ReasoningEngine(embed_fn=lambda q: np.zeros(384))


def _conclusions(inferences):
    return [i.conclusion for i in inferences]


def test_deductive_inference_keeps_direction_when_seed_is_the_target():
    norvalia = _Node("n", "Norvalia")
    europa = _Node("e", "Europa")
    edge = _Edge("n", "e", "part_of", "hierarchical")
    onto = _Ontology([norvalia, europa], [edge], search_order=["e"])

    inferences = _engine()._deductive_reasoning(
        "Norvalia Europa", onto, np.zeros(384))

    assert "Norvalia part_of Europa" in _conclusions(inferences)
    assert "Europa part_of Norvalia" not in _conclusions(inferences)


def test_two_hop_deduction_anchors_the_second_edge_at_its_source():
    a = _Node("a", "Alfa")
    b = _Node("b", "Beta")
    c = _Node("c", "Gamma")
    first = _Edge("a", "b", "part_of", "hierarchical")
    second = _Edge("b", "c", "part_of", "hierarchical")
    onto = _Ontology([a, b, c], [first, second], search_order=["a"])

    inferences = _engine()._deductive_reasoning(
        "Alfa Beta Gamma", onto, np.zeros(384))

    # The second hop starts at Beta, not at the seed Alfa.
    assert "Beta part_of Gamma" in _conclusions(inferences)
    assert "Alfa part_of Gamma" not in _conclusions(inferences)


def test_causal_inference_keeps_direction_when_target_is_seen_first():
    pioggia = _Node("p", "Pioggia")
    allagamento = _Node("a", "Allagamento")
    edge = _Edge("p", "a", "causes", "causal")
    kg = _KG([allagamento, pioggia], [edge], search_order=["a", "p"])

    inferences = _engine()._causal_reasoning("perché allagamento", kg)

    assert "Pioggia causes Allagamento" in _conclusions(inferences)
    assert "Allagamento causes Pioggia" not in _conclusions(inferences)
