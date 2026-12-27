"""The semantic-graph routes read the Relation fields that exist (source_id, target_id, weight).

They raised AttributeError as soon as the SemanticGraph held a relation, which
became the normal case once consolidated facts are projected into it.
"""
import asyncio

import numpy as np

from api.routes import language as routes
from core.semantic_graph import SemanticGraph


def _graph():
    g = SemanticGraph()
    a = g.add_concept("Sole", np.ones(4), source="test")
    b = g.add_concept("luce", np.zeros(4) + 0.5, source="test")
    g.relate(a, b, relation_type="produces", weight=0.6)
    return g, a, b


def test_concepts_route_with_a_relation(monkeypatch):
    g, a, b = _graph()
    monkeypatch.setattr(routes, "semantic_graph", g)
    out = asyncio.run(routes.language_concepts())
    sole = next(c for c in out["concepts"] if c["id"] == a)
    assert sole["relations"] == [{"target": b, "type": "produces", "strength": 0.6}]


def test_graph_route_links_point_at_node_ids(monkeypatch):
    g, a, b = _graph()
    monkeypatch.setattr(routes, "semantic_graph", g)
    out = asyncio.run(routes.semantic_graph_route())
    ids = {n["id"] for n in out["nodes"]}
    assert out["links"] == [{"source": a, "target": b, "type": "produces", "strength": 0.6}]
    assert {a, b} <= ids


def test_substrate_route_without_symbol_memory(monkeypatch):
    class _Lazy:
        def _get(self):
            return None
    monkeypatch.setattr(routes, "symbol_memory", _Lazy())
    out = asyncio.run(routes.language_substrate_state())
    assert "symbols_count" not in out
