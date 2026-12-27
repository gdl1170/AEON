"""AIR's anti-hallucination gate must read the semantic graph's real schema.

``SemanticGraph.Relation`` carries ``source_id`` / ``target_id``.  ``AIR._graph_support``
read ``rel.source`` / ``rel.target``: every call raised ``AttributeError``, the
error was swallowed, and a proposition that IS in the graph was never classified
``SUPPORTED``.  The defect stayed latent while the semantic graph was empty and
surfaced once consolidated facts were projected into it.
"""
import numpy as np

from core.air import AIRRepresentationEngine, SupportStatus
from core.semantic_graph import SemanticGraph


def _graph():
    g = SemanticGraph()
    a = g.add_concept("Velmora", np.zeros(4))
    b = g.add_concept("Norvalia", np.zeros(4))
    c = g.add_concept("Tirsenna", np.zeros(4))
    g.relate(a, b, "part_of")
    return g, a, b, c


def test_proposition_in_the_graph_is_supported():
    g, *_ = _graph()
    air = AIRRepresentationEngine()
    air.bind(semantic_graph=g)
    prop = air.register_proposition("il Velmora", "part_of", "Norvalia")
    assert prop.status == SupportStatus.SUPPORTED


def test_reverse_direction_is_not_supported_for_a_typed_relation():
    g, *_ = _graph()
    air = AIRRepresentationEngine()
    air.bind(semantic_graph=g)
    prop = air.register_proposition("Norvalia", "part_of", "Velmora")
    assert prop.status != SupportStatus.SUPPORTED


def test_unrelated_known_concepts_stay_a_hypothesis():
    g, *_ = _graph()
    air = AIRRepresentationEngine()
    air.bind(semantic_graph=g)
    assert air._graph_support(air.register_proposition("Velmora", "x", "Tirsenna")) is False


def test_graph_support_does_not_raise_on_the_real_relation_type(caplog):
    g, *_ = _graph()
    air = AIRRepresentationEngine()
    air.bind(semantic_graph=g)
    air.register_proposition("Velmora", "part_of", "Norvalia")
    assert "has no attribute" not in caplog.text
