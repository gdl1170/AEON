"""RelationalDensityAudit — misure su KG reale (structural + anchoring + groundedness)."""

import numpy as np
import pytest

from core.density_audit import RelationalDensityAudit


class FakeNode:
    def __init__(self, nid, label, node_type="Concept"):
        self.id = nid
        self.label = label
        self.node_type = node_type


class FakeEdge:
    def __init__(self, sid, tid, rtype, category="causal",
                 confidence=0.8, weight=1.0, evidence=None, source=None,
                 obsolete=False):
        self.id = f"e_{sid}_{tid}"
        self.source_id = sid
        self.target_id = tid
        self.relation_type = rtype
        self.category = category
        self.confidence = confidence
        self.weight = weight
        self.evidence = evidence or []
        self.source = source
        self.obsolete = obsolete


class FakeKG:
    def __init__(self, nodes, edges):
        self.nodes = {n.id: n for n in nodes}
        self.edges = edges
        for n in nodes:
            n.embedding = np.zeros(384)

    def get_edges(self, nid):
        return [e for e in self.edges
                if e.source_id == nid or e.target_id == nid]

    def search(self, q_emb, top_k=5):
        return [n for n in self.nodes.values()][:top_k]


def zero_embed(text):
    return np.zeros(384)


MINI_NODES = [FakeNode("a", "Python"), FakeNode("b", "LinguaggioProgrammazione"),
              FakeNode("c", "Linguaggio di marcatura")]
MINI_EDGES = [
    FakeEdge("a", "b", "is_a", category="causal",
             evidence=["fonte-1"], source="test", obsolete=False),
    FakeEdge("a", "c", "maybe", category="hierarchical", obsolete=True),
]


def make_kg(nodes=MINI_NODES, edges=MINI_EDGES):
    return FakeKG(nodes, edges)


def test_structural_density_real_counts():
    kg = make_kg()
    rep = RelationalDensityAudit(kg, zero_embed).structural()
    assert rep["nodes"] == 3
    assert rep["edges"] == 2
    assert rep["edge_density_per_node"] == pytest.approx(2 / 3, abs=1e-3)
    assert rep["connected_nodes_ratio"] == pytest.approx(3 / 3)
    assert rep["relation_type_distribution"] == {"is_a": 1, "maybe": 1}
    assert rep["edges_with_evidence"] == 1
    assert rep["edges_with_source"] == 1
    assert rep["non_obsolete_edges"] == 1


def test_structural_isolated_node_lowers_density():
    iso = FakeNode("z", "Isolato")
    kg = make_kg(nodes=MINI_NODES + [iso])
    rep = RelationalDensityAudit(kg, zero_embed).structural()
    assert rep["connected_nodes_ratio"] == pytest.approx(3 / 4)
    assert rep["nodes"] == 4


def test_inference_edge_anchoring_provable():
    kg = make_kg()
    out = RelationalDensityAudit(kg, zero_embed).inference_anchoring(
        ["cos'è il Python?"])
    totals = {o["reasoning_type"]: o for o in out}
    # la strategia causale deve avere un'anchoring provato su (a,b)
    causal = totals.get("causal", {})
    assert causal.get("inferences", 0) >= 1
    assert causal.get("edge_anchored", 0) >= 1


def test_groundedness_completed_on_connected_kg():
    kg = make_kg()
    res = RelationalDensityAudit(kg, zero_embed).groundedness(
        ["cos'è il Python?"])
    assert res["grounded_status"].get("completed", 0) >= 1


def test_empty_kg_confesses_no_ground():
    kg = make_kg(nodes=[], edges=[])
    res = RelationalDensityAudit(kg, zero_embed).groundedness(
        ["cos'è il Python?"])
    assert res["grounded_status"].get("no_inference_found", 0) >= 1
    assert res["grounded_rate"] == 0.0


def test_inference_anchoring_requires_existing_relation():
    # un'inferenza che cita relation: inexistente NON conta come ancorata
    kg = make_kg(nodes=[], edges=[])
    out = RelationalDensityAudit(kg, zero_embed).inference_anchoring(
        ["domanda qualsiasi"])
    # nessun arco reale -> nessun tipo può dichiarare anchoring
    assert all(o["edge_anchored"] == 0 for o in out)
