"""Boot does not encode again the labels whose embedding the graph already holds.

24 of 26 seconds of a restore went into encoding 3,126 labels one at a time,
while every node carries the bit-identical vector.
"""
from types import SimpleNamespace as NS

import numpy as np

from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX
from core.semantic_graph import SemanticGraph
from core.semantic_graph_projection import SemanticGraphProjection


def _graph(embedding):
    nodes = {"a": NS(label="Python", embedding=np.ones(8)),
             "b": NS(label="linguaggio", embedding=embedding)}
    edge = NS(id="e1", source_id="a", target_id="b", relation_type="is_a", confidence=0.8,
              obsolete=False, rules=[VALIDATED_RULE_PREFIX + "c1"])
    return NS(nodes=nodes, edges=[edge])


def test_stored_embeddings_are_reused():
    encoded = []
    graph = SemanticGraph()
    projection = SemanticGraphProjection(graph, lambda t: encoded.append(t) or np.zeros(8))
    assert projection.project_existing(_graph(np.full(8, 2.0))) == 1
    assert encoded == []
    assert np.array_equal(graph.find_concept("linguaggio").embedding, np.full(8, 2.0))


def test_a_missing_embedding_is_still_encoded():
    encoded = []
    projection = SemanticGraphProjection(SemanticGraph(), lambda t: encoded.append(t) or np.ones(8))
    assert projection.project_existing(_graph(None)) == 1
    assert encoded == ["linguaggio"]


def test_neuron_seeding_reuses_them_too():
    from core.state_manager import AEONState

    seen = {}
    engine = NS(embed_text=lambda t: seen.setdefault(t, np.zeros(8)),
                seed_from_knowledge=lambda items, relations: {"items": items})
    graph = _graph(np.full(8, 2.0))
    out = AEONState._seed_knowledge_neurons(NS(knowledge_graph=graph, engine=engine))
    assert seen == {}
    assert [(label, emb.tolist()) for label, emb, _ in out["items"]] == [
        ("linguaggio", [2.0] * 8), ("Python", [1.0] * 8)]
