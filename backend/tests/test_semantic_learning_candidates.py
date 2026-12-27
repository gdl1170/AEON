import sys

sys.path.insert(0, '.')

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.semantic_learning_layer import SemanticLearningLayer

# Rumor-text with Italian function words that must never become concepts
# (the Alfabit bypass-noise corpus: Altre, Numerose, Incuriosire).
RUMOR_TEXT = (
    "Altre sono convenzioni sociali.\n"
    "Numerose sono state le segnalazioni.\n"
    "Incuriosire è un verbo transitivo.\n"
    "Python è un linguaggio di programmazione.\n"
)

_FUNCTION_LABELS = {"Altre", "altre", "Numerose", "numerose", "Incuriosire", "incuriosire"}


def _pipeline():
    g = EnhancedKnowledgeGraph()
    acquisition = KnowledgeAcquisitionEngine(knowledge_graph=g)
    layer = SemanticLearningLayer(
        knowledge_graph=g,
        embed_fn=lambda t: np.zeros(8),
    )
    layer.set_acquisition(acquisition)
    return layer, acquisition, g


class TestSubmitCandidates:
    def test_routes_through_candidate_pipeline(self):
        layer, acquisition, g = _pipeline()
        report = layer.submit_candidates(RUMOR_TEXT, source="test_rumor.md")

        assert report["success"] is True
        assert report["candidates_submitted"] > 0
        assert report["candidates_validated"] == report["candidates_submitted"]
        assert report["nodes_ingested"] == 0

    def test_function_words_never_become_concepts(self):
        layer, acquisition, g = _pipeline()
        _report = layer.submit_candidates(RUMOR_TEXT, source="test_rumor.md")

        node_labels = {n.label for n in g.nodes.values()}
        assert not (_FUNCTION_LABELS & node_labels), node_labels
        for c in acquisition.candidates.all():
            assert c.subject not in _FUNCTION_LABELS
            assert c.object not in _FUNCTION_LABELS

        python = g.find_node("Python")
        assert python is not None
        assert any("test_rumor.md" in s for s in python.sources)

    def test_validated_nodes_have_computed_confidence(self):
        layer, acquisition, g = _pipeline()
        _report = layer.submit_candidates(RUMOR_TEXT, source="test_rumor.md")

        python = g.find_node("Python")
        assert python is not None
        conf = float(python.confidence)
        assert 0.0 < conf < 1.0
        assert not (0.795 < conf < 0.805)  # not the legacy hardcoded 0.8

    def test_no_acquisition_is_noop(self):
        layer = SemanticLearningLayer(
            knowledge_graph=EnhancedKnowledgeGraph(),
            embed_fn=lambda t: np.zeros(8),
        )
        report = layer.submit_candidates(RUMOR_TEXT, source="x.md")
        assert report["success"] is False
        assert report["candidates_submitted"] == 0
