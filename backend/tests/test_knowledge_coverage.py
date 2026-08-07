"""KnowledgeCoverageService tests (spec v6.0 s.12).

Coverage per subtopic is derived from real stored evidence only.
"""

import numpy as np
import pytest

from core.domain_knowledge import KnowledgeProfile
from core.evolutionary_memory import KnowledgeItem
from core.knowledge_coverage import KnowledgeCoverageService, SubtopicCoverage


class _FakeConsolidated:
    def __init__(self, items):
        self.items = {f"i{i}": it for i, it in enumerate(items)}

    def get_all(self):
        return list(self.items.values())


class _FakeEphemeral:
    def __init__(self, items):
        self.items = list(items)

    def get_all(self):
        return self.items


class _FakeMemory:
    def __init__(self, consolidated=None, ephemeral=None):
        self.consolidated = _FakeConsolidated(consolidated or [])
        self.ephemeral = _FakeEphemeral(ephemeral or [])


class _FakeNode:
    def __init__(self, label, node_id, confidence=0.7):
        self.label = label
        self.id = node_id
        self.confidence = confidence


class _FakeKG:
    def __init__(self, nodes):
        self.nodes = {n.id: n for n in nodes}


class _FakeConcept:
    def __init__(self, label, confidence=0.6):
        self.linguistic_name = label
        self.label = label
        self.confidence = confidence


class _FakeConcepts:
    def __init__(self, items):
        self.concepts = {f"c{i}": c for i, c in enumerate(items)}


def _item(content, confidence=0.8):
    return KnowledgeItem(
        id="x", content=content, embedding=np.zeros(4), confidence=confidence,
        creation_time=0, last_access=0, access_count=3, source="test",
    )


class TestKnowledgeCoverage:
    def test_subtopic_with_evidence_has_coverage(self):
        memory = _FakeMemory(consolidated=[
            _item("Python variabili e assegnazione"),
            _item("Python liste e tuple"),
        ])
        svc = KnowledgeCoverageService(
            memory=memory, knowledge_graph=None, concept_formation=None,
        )
        result = svc.coverage("Python", subtopics=["variabili"])
        assert result["known"] > 0.0
        assert result["missing"] == round(100.0 - result["known"], 1)
        subtopic = result["subtopics"][0]
        assert subtopic["subtopic"] == "variabili"
        assert subtopic["coverage_pct"] > 0.0
        assert subtopic["sources_count"] >= 1

    def test_unknown_subtopic_has_zero_coverage(self):
        svc = KnowledgeCoverageService(
            memory=_FakeMemory(), knowledge_graph=None, concept_formation=None,
        )
        result = svc.coverage("Python", subtopics=["metaclassi"])
        assert result["known"] == 0.0
        assert result["missing"] == 100.0
        assert result["subtopics"][0]["coverage_pct"] == 0.0

    def test_graph_and_concepts_contribute(self):
        kg = _FakeKG([_FakeNode("decoratori", "n1"), _FakeNode("classi", "n2")])
        concepts = _FakeConcepts([_FakeConcept("generatori"), _FakeConcept("async")])
        svc = KnowledgeCoverageService(
            memory=_FakeMemory(), knowledge_graph=kg, concept_formation=concepts,
        )
        result = svc.coverage("Python", subtopics=["decoratori", "generatori", "async"])
        by_name = {s["subtopic"]: s for s in result["subtopics"]}
        assert by_name["decoratori"]["coverage_pct"] > 0.0
        assert by_name["generatori"]["coverage_pct"] > 0.0
        assert by_name["async"]["coverage_pct"] > 0.0

    def test_ordering_by_coverage(self):
        memory = _FakeMemory(consolidated=[
            _item("variabili e assegnazione in python"),
        ])
        svc = KnowledgeCoverageService(memory=memory)
        result = svc.coverage("Python", subtopics=["variabili", "metaclassi"])
        pcts = [s["coverage_pct"] for s in result["subtopics"]]
        assert pcts == sorted(pcts, reverse=True)

    def test_default_subtopics_from_profile(self):
        profile = KnowledgeProfile(name="Python", related_concepts=["liste", "tuple"])
        svc = KnowledgeCoverageService(memory=_FakeMemory())
        result = svc.coverage("Python", profile=profile)
        subtopics = [s["subtopic"] for s in result["subtopics"]]
        assert "liste" in subtopics
        assert "tuple" in subtopics

    def test_subtopic_to_dict(self):
        item = SubtopicCoverage(domain="Python", subtopic="liste", coverage_pct=92.0)
        data = item.to_dict()
        assert data["domain"] == "Python"
        assert data["coverage_pct"] == 92.0
