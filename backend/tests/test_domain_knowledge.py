"""DomainKnowledgeService + KnowledgeComposer tests.

These use a lightweight fake state (no full AEON boot) to verify
search, profile building, provenance and non-generative guarantees.
"""

import time

import numpy as np

from core.domain_knowledge import (
    KNOWLEDGE_LEVEL_CAPABILITY,
    KNOWLEDGE_LEVEL_KNOWLEDGE,
    KNOWLEDGE_LEVEL_MEMORY,
    DomainKnowledgeService,
)
from core.evolutionary_memory import KnowledgeItem
from core.knowledge_composer import KnowledgeComposer


class _FakeMemory:
    def __init__(self):
        self.consolidated = _Store()
        self.ephemeral = _StoreEphemeral()


class _Store:
    def __init__(self):
        self.items = {}

    def get_all(self):
        return list(self.items.values())


class _StoreEphemeral:
    def __init__(self):
        self.items = []

    def get_all(self):
        return self.items


class _FakeConcepts:
    def __init__(self, items):
        self.concepts = items


class _FakeNode:
    def __init__(self, label, node_id, confidence=0.6, description="", source="doc",
                 verified=True):
        self.label = label
        self.id = node_id
        self.confidence = confidence
        self.description = description
        self.source = source
        self.verified = verified
        self.sources = [source]


class _FakeEdge:
    def __init__(self, source_id, target_id):
        self.source_id = source_id
        self.target_id = target_id


class _FakeKG:
    def __init__(self, nodes, edges=None):
        self.nodes = {n.id: n for n in nodes}
        self.edges = edges or []

    def get_edges(self, node_id):
        return [e for e in self.edges
                if e.source_id == node_id or e.target_id == node_id]


class _FakeProcedure:
    def __init__(self, name, category, description="", confidence=0.7, tags=None):
        self.name = name
        self.category = category
        self.description = description
        self.confidence = confidence
        self.tags = tags or []


class _FakeProcedural:
    def __init__(self, procedures):
        self.procedures = procedures


class _FakeCandidates:
    def count(self, state=None):
        return 1


def _item(content, conf, source="documento", item_id=None):
    return KnowledgeItem(
        id=item_id or f"it_{abs(hash(content)) % 99999}",
        content=content,
        embedding=np.zeros(64),
        confidence=conf,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source=source,
    )


def _build_service(python_memories=True):
    memory = _FakeMemory()
    if python_memories:
        memory.consolidated.items["a"] = _item(
            "Python è un linguaggio di programmazione per machine learning", 0.85)
        memory.consolidated.items["b"] = _item(
            "Pandas e NumPy sono librerie Python per analisi dati", 0.8)
    # Internal artifacts must be filtered
    memory.consolidated.items["c"] = _item(
        "New pattern from: cosa hai appreso su python", 0.5)
    memory.consolidated.items["d"] = _item(
        "concept_12345678 è un concetto interno", 0.4)

    node = _FakeNode("python", "n1", confidence=0.75,
                     description="linguaggio di programmazione")
    kg = _FakeKG([node], edges=[_FakeEdge("n1", "n2")])
    kg.nodes["n2"] = _FakeNode("machine_learning", "n2")

    concepts = {
        "c1": _FakeConcept()
    }
    return DomainKnowledgeService(
        concept_formation=_FakeConcepts(concepts),
        knowledge_graph=kg,
        memory=memory,
        procedural_memory=_FakeProcedural({}),
        embed_fn=lambda x: np.zeros(64),
    )


class _FakeConcept:
    linguistic_name = "python"
    label = "python"
    confidence = 0.7
    properties = {"linguistic_name": "python"}
    relations = [{"target": "machine_learning", "type": "related", "strength": 0.6}]

    def to_dict(self):
        return {
            "id": "c1",
            "label": self.label,
            "linguistic_name": self.linguistic_name,
            "confidence": self.confidence,
            "properties": self.properties,
            "relations": self.relations,
        }


class TestDomainKnowledgeService:
    def test_search_domain_finds_memories(self):
        service = _build_service()
        profile = service.search_domain("python")
        assert profile.name == "python"
        assert len(profile.sources) >= 3  # 2 memories + graph node + concept
        assert profile.confidence > 0
        assert "python" in str(profile.sources[0]["content"]).lower()

    def test_internal_artifacts_filtered(self):
        service = _build_service()
        profile = service.search_domain("python")
        joined = " ".join(s.get("content", "") for s in profile.sources).lower()
        assert "new pattern from" not in joined
        assert "concept_12345678" not in joined

    def test_related_concepts_from_graph_and_concept(self):
        service = _build_service()
        profile = service.search_domain("python")
        assert "machine_learning" in profile.related_concepts

    def test_definition_from_graph_description(self):
        service = _build_service()
        profile = service.search_domain("python")
        assert "linguaggio di programmazione" in profile.definition

    def test_level_memory_when_no_procedures(self):
        service = _build_service()
        profile = service.search_domain("python")
        assert profile.level in (KNOWLEDGE_LEVEL_MEMORY, KNOWLEDGE_LEVEL_KNOWLEDGE)

    def test_level_capability_with_procedures(self):
        service = _build_service()
        service._procedural = _FakeProcedural({
            "p1": _FakeProcedure("debug python", "python")
        })
        profile = service.search_domain("python")
        assert profile.level == KNOWLEDGE_LEVEL_CAPABILITY

    def test_unknown_domain_no_invention(self):
        service = _build_service()
        profile = service.search_domain("quantum fisica ignota")
        report = service.domain_report("quantum fisica ignota", profile)
        assert "Non ho conoscenza registrata" in report
        assert profile.confidence == 0.0

    def test_domain_report_structure(self):
        service = _build_service()
        report = service.domain_report("python")
        assert "# Conoscenza su python" in report
        assert "## Cosa so di python" in report
        assert "## Da dove deriva" in report
        assert "## Limiti" in report or "## Cosa non so ancora" in report

    def test_evolution_link_empty_without_observatory(self):
        service = _build_service()
        assert service.evolution_link("python", None) == {}


class TestKnowledgeComposer:
    def test_course_composition(self):
        service = _build_service()
        composer = KnowledgeComposer(domain_service=service, candidate_store=_FakeCandidates())
        artifact = composer.compose_course("python")
        assert artifact.kind == "course"
        assert artifact.modules, "deve avere almeno un modulo"
        assert artifact.confidence > 0
        text = artifact.to_text()
        assert "Modulo 1" in text

    def test_course_ordered_base_to_advanced(self):
        service = _build_service()
        composer = KnowledgeComposer(domain_service=service, candidate_store=_FakeCandidates())
        artifact = composer.compose_course("python")
        levels = [m.level for m in artifact.modules]
        base_idx = levels.index("base") if "base" in levels else None
        if base_idx is not None:
            assert base_idx == 0

    def test_course_unknown_domain_refuses(self):
        service = _build_service()
        composer = KnowledgeComposer(domain_service=service, candidate_store=_FakeCandidates())
        artifact = composer.compose_course("falconeria nucleare")
        assert artifact.confidence == 0.0
        assert "senza allucinare" in artifact.summary

    def test_explanation_composition(self):
        service = _build_service()
        composer = KnowledgeComposer(domain_service=service, candidate_store=_FakeCandidates())
        artifact = composer.compose_explanation("python")
        assert artifact.kind == "explanation"
        text = artifact.to_text()
        assert "Spiegazione di python" in text

    def test_synthesis_composition(self):
        service = _build_service()
        composer = KnowledgeComposer(domain_service=service, candidate_store=_FakeCandidates())
        artifact = composer.compose_synthesis("python")
        assert artifact.kind == "synthesis"
        assert "Sintesi" in artifact.title

    def test_artifact_sources_have_provenance(self):
        service = _build_service()
        composer = KnowledgeComposer(domain_service=service)
        artifact = composer.compose_course("python")
        for s in artifact.sources:
            assert s.get("type") in ("memoria", "grafo", "concetto", "procedura")
            assert "confidence" in s
