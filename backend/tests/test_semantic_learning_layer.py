import sys

sys.path.insert(0, '.')

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.semantic_learning_layer import SemanticLearningLayer

SAMPLE = """Python è un linguaggio di programmazione interpretato.
Python supporta la programmazione orientata agli oggetti.
Python ha funzioni e classi.
Il modulo NumPy è una libreria per il calcolo numerico.
Per esempio, si può calcolare la media di una lista con numpy.mean().
```python
def somma(a, b):
    return a + b
```
Cache migliora la performance delle applicazioni.
Tim e Sie mostrano gli interni durante un nuovo post."""


def _layer():
    g = EnhancedKnowledgeGraph()
    return SemanticLearningLayer(knowledge_graph=g, embed_fn=lambda t: np.zeros(8)), g


class TestExtraction:
    def test_extracts_concepts_and_relations(self):
        layer, _ = _layer()
        ex = layer.extract(SAMPLE)
        assert any(c.label == "Python" for c in ex.concepts)
        assert any(c.label == "Cache" for c in ex.concepts)
        assert not any(c.label in ("Tim", "Sie") for c in ex.concepts)
        rel = {(r.source, r.relation_type, r.target) for r in ex.relations}
        assert ("Python", "is_a", "linguaggio di programmazione interpretato") in rel
        assert ("Python", "supports", "programmazione orientata agli oggetti") in rel
        assert ("Python", "has", "funzioni e classi") in rel

    def test_extracts_code_and_examples(self):
        layer, _ = _layer()
        ex = layer.extract(SAMPLE)
        assert len(ex.code_snippets) >= 1
        assert any("def somma" in c for c in ex.code_snippets)
        assert len(ex.examples) >= 1

    def test_extracts_reasonings_and_procedures(self):
        layer, _ = _layer()
        ex = layer.extract(SAMPLE)
        assert len(ex.procedures) >= 1


class TestLearn:
    def test_learn_builds_graph(self):
        layer, g = _layer()
        report = layer.learn(SAMPLE, source="test_doc.md")
        node = g.find_node("Python")
        assert node is not None
        assert node.node_type == "language"
        assert node.description
        assert "test_doc.md" in node.sources
        rel_types = {e.relation_type for e in g.get_edges(node.id)}
        assert {"is_a", "supports", "has"} <= rel_types
        assert report["rejected"] == []
        assert "Tim" not in [n.label for n in g.nodes.values()]

    def test_learn_splits_compound_targets(self):
        layer, g = _layer()
        layer.learn("Python ha funzioni e classi.", source="a.md")
        node = g.find_node("Python")
        targets = {g.nodes[e.target_id].label for e in g.get_edges(node.id, "has")}
        assert targets == {"funzione", "classe"}

    def test_learn_singularizes_italian_plurals(self):
        layer, g = _layer()
        layer.learn("Python ha funzioni e classi.", source="a.md")
        assert g.find_node("funzione") is not None
        assert g.find_node("classe") is not None

    def test_repeated_source_increases_consolidation(self):
        layer, g = _layer()
        layer.learn("Python è un linguaggio.", source="s1.md")
        first = g.find_node("Python").consolidation_score
        layer.learn("Python è un linguaggio molto usato.", source="s2.md")
        second = g.find_node("Python").consolidation_score
        assert len(g.find_node("Python").sources) == 2
        assert second > first

    def test_learn_without_graph_is_noop(self):
        layer = SemanticLearningLayer(knowledge_graph=None)
        report = layer.learn(SAMPLE, source="x.md")
        assert report["created"] == []


class TestImportProfile:
    def test_import_profile_creates_domain_node(self):
        layer, g = _layer()

        class Profile:
            name = "python"
            definition = "Python è un linguaggio di programmazione."
            category = "language"
            confidence = 0.8
            related_concepts = ["funzione", "classe"]
            examples = ["print('ciao')"]
            sources = [{"source": "doc1.md"}, {"source": "doc2.md"}]
            relations = [{"relation_type": "supports", "target": "OOP"}]

        report = layer.import_profile("python", Profile())
        node = g.find_node("python")
        assert node is not None
        assert "doc1.md" in node.sources
        assert "doc2.md" in node.sources
        assert node.description == Profile.definition
        assert report["relations"]
        related = {g.nodes[e.target_id].label for e in g.get_edges(node.id)}
        assert "funzione" in related and "OOP" in related
