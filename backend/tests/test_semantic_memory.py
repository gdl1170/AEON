import sys

sys.path.insert(0, '.')

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.semantic_learning_layer import SemanticLearningLayer
from core.semantic_memory import SemanticMemorySystem


def _build():
    g = EnhancedKnowledgeGraph()
    layer = SemanticLearningLayer(knowledge_graph=g, embed_fn=lambda t: np.zeros(8))
    layer.learn(
        "Python è un linguaggio di programmazione interpretato.\n"
        "Python supporta la programmazione orientata agli oggetti.\n"
        "Python ha funzioni e classi.\n"
        "Cache migliora la performance delle applicazioni.",
        source="doc1.md",
    )
    layer.learn("Python ha librerie come NumPy.", source="doc2.md")
    return SemanticMemorySystem(knowledge_graph=g), g


class TestSelfMemoryView:
    def test_view_structure(self):
        sm, _ = _build()
        view = sm.get("Python")
        assert view.exists
        assert view.category == "language"
        assert view.definition
        assert view.connections >= 4
        assert view.documents == ["doc1.md", "doc2.md"]
        assert any(r["relation_type"] == "is_a" for r in view.relations)
        assert view.tier in ("candidate", "short_term", "long_term")
        assert 0 <= view.consolidation <= 100
        assert view.first_learned > 0
        assert view.last_updated >= view.first_learned

    def test_missing_concept(self):
        sm, _ = _build()
        view = sm.get("GoLang")
        assert not view.exists
        assert view.connections == 0

    def test_code_examples_detection(self):
        sm, g = _build()
        n = g.find_node("Python")
        with authorized_write("knowledge_acquisition_engine"):
            g.add_example(n.id, "def f():\n    return 1")
        view = sm.get("Python")
        assert any("def f()" in c for c in view.code_examples)


class TestSearch:
    def test_search_ranks_by_query(self):
        sm, _ = _build()
        results = sm.search("py")
        assert results and results[0]["name"] == "Python"

    def test_search_empty_query_lists(self):
        sm, _ = _build()
        results = sm.search("", limit=50)
        assert len(results) >= 5


class TestSeparation:
    def test_separation_report(self):
        sm, _ = _build()
        report = sm.separation_report()
        assert set(report) == {"episodic", "semantic", "reasoning", "document", "tiers"}
        assert report["semantic"]["concepts"] >= 5
        assert report["semantic"]["relations"] >= 4
        assert report["tiers"]["candidate"] >= 0
        assert "total" in report["reasoning"]
