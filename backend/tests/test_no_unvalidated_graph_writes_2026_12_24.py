"""Nothing without an extracted sentence enters the graph (2026-12-24).

Two secondary paths wrote through ``ingest_node`` / ``ingest_edge``, which do
not validate a candidate: a passage's first 50 characters as a node, and two
relations read from an embedding similarity.
"""
import ast
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core.cognitive_learning_controller import CognitiveLearningController
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.kacf_engine import KACFEngine, KnowledgePhase
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from models.state import CognitiveKnowledgeState

CORE = Path(__file__).resolve().parents[1] / "core"


def _embed(_text=""):
    return np.ones(16) / 4.0


@pytest.fixture
def graph():
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, embed_fn=_embed)
    assert kae.ingest_node("Python", source="file:seed") is not None
    assert kae.ingest_node("Django", source="file:seed") is not None
    return kg, kae


def _snapshot(kg):
    return sorted(n.label for n in kg.nodes.values()), len(kg.edges)


def _item(content, confidence):
    return KnowledgeItem(id=content[:6], content=content, embedding=_embed(),
                         confidence=confidence, creation_time=0.0,
                         last_access=0.0, access_count=0, source="file:seed")


class _Ontology:
    def __init__(self):
        self.added, self.related = [], []

    def add_concept(self, name, **_kw):
        self.added.append(name)
        return name

    def find_node(self, name):
        return SimpleNamespace(id=name, name=name, embedding=_embed())

    def relate(self, *args, **_kw):
        self.related.append(args)
        return "rel"


def _controller(kg, kae, ontology):
    return CognitiveLearningController(
        knowledge_graph=kg, memory=EvolutionaryMemory(),
        ontology_engine=ontology, acquisition=kae)


def test_the_opening_of_a_passage_is_not_a_graph_node(graph):
    kg, kae = graph
    before, ontology = _snapshot(kg), _Ontology()
    _controller(kg, kae, ontology)._update_ontology(
        _item("Python programming language", 0.9),
        CognitiveKnowledgeState.HYPOTHESIS)
    assert ontology.added == ["Python programming language"]
    assert _snapshot(kg) == before


def test_a_similarity_conflict_lowers_confidence_without_a_graph_edge(graph):
    kg, kae = graph
    before = _snapshot(kg)
    incoming = _item("Python is a simple language", 0.8)
    _controller(kg, kae, _Ontology())._handle_conflict(
        incoming, {"existing": _item("Django is a full framework", 0.9)})
    assert incoming.confidence == pytest.approx(0.64)
    assert _snapshot(kg) == before


def test_embedding_similarity_stays_in_the_ontology(graph):
    kg, kae = graph
    before, ontology = _snapshot(kg), _Ontology()
    engine = KACFEngine(EvolutionaryMemory(), ontology, kg, None, None,
                        embed_fn=_embed, acquisition=kae)
    item = SimpleNamespace(item_id="item-1", phase=KnowledgePhase.CONCEPTUALIZED,
                           concepts=["Python", "Django"], patterns=[])
    engine._items["item-1"] = item
    engine._update_quality_metrics = lambda: None
    assert engine.build_ontology("item-1") == 1
    assert len(ontology.related) == 1
    assert item.phase is KnowledgePhase.ONTOLOGIZED
    assert _snapshot(kg) == before


def test_only_the_unused_semantic_paths_still_call_the_direct_writers():
    """A new caller of the unvalidated writers must be a deliberate choice."""
    callers = set()
    for path in CORE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"ingest_node", "ingest_edge"}):
                callers.add(path.name)
    assert callers == {"semantic_learning_layer.py"}
