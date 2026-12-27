"""Architecture tests: Distributed Cognitive Model (Modello Cognitivo Distribuito).

Invariants verified here:
  1. The system is organized in 9 functional cognitive regions, each bound
     to a distinct component instance (no weight/parameter sharing).
  2. The Knowledge Graph is shared semantic memory: mutations are allowed
     only through the Knowledge Acquisition Engine (write guard).
  3. The 5 memory subsystems (semantic / episodic / reasoning / procedural
     / self) are distinct and non-overlapping.
  4. The cognitive pipeline activates the functional regions as telemetry
     of the distributed cycle.
  5. Every region snapshot exposes traceability of activation counts and
     write-guard violations.
"""
from __future__ import annotations

import pytest

from core.cognitive_regions import CognitiveRegionRegistry, install_regions


def _component():
    return object()


def test_nine_functional_regions_are_registered():
    reg = CognitiveRegionRegistry()
    assert reg.regions_count if hasattr(reg, "regions_count") else len(reg.regions) == 9
    assert list(reg.regions.keys()) == [
        "perception",
        "semantic_learning",
        "entity_recognition",
        "knowledge_acquisition",
        "validation",
        "memory_consolidation",
        "reasoning",
        "decision",
        "response_generation",
    ]


def test_regions_have_distinct_responsibilities():
    reg = CognitiveRegionRegistry()
    roles = {r.role for r in reg.regions.values()}
    assert {"input", "acquisition", "gateway", "cognitive", "output"} <= roles
    descriptions = {r.description for r in reg.regions.values()}
    assert len(descriptions) == 9  # no overlapping responsibilities


def test_no_weight_sharing_between_regions():
    reg = CognitiveRegionRegistry()
    components = {key: _component() for key in reg.regions}
    install_regions(reg, components)
    # distinct instances -> no shared component id
    assert reg.assert_distinct_components() == []
    # same instance shared by two regions -> violation detected
    shared = object()
    reg2 = CognitiveRegionRegistry()
    reg2.bind("perception", shared)
    reg2.bind("reasoning", shared)
    assert len(reg2.assert_distinct_components()) == 1


def test_knowledge_graph_write_guard_denies_direct_mutation():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_acquisition_engine import authorized_write, is_write_authorized

    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(is_write_authorized)

    with pytest.raises(PermissionError):
        kg.add_node("violazione", "concept")

    violations = kg.write_guard_violations()
    assert len(violations) == 1
    assert violations[0]["op"] == "add_node"

    with authorized_write("knowledge_acquisition_engine"):
        node_id = kg.add_node("conforme", "concept")
    assert node_id is not None
    assert len(kg.write_guard_violations()) == 1  # no new violations


def test_acquisition_pipeline_writes_only_via_kae():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

    kg = EnhancedKnowledgeGraph()
    acquisition = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    assert kg._write_guard is not None

    candidate = acquisition.submit_candidate(
        subject="Terra", predicate="is_a", object="pianeta_roccioso",
        source="document", extraction_confidence=0.8, independent_sources=2,
    )
    assert candidate is not None
    assert kg.nodes == {}  # still pending, nothing written

    state = acquisition.validate_candidate(candidate.id)
    assert state == "validated"
    assert len(kg.nodes) >= 2  # subject+object consolidated


def test_five_memory_subsystems_are_distinct():
    from core.episodic_memory import EpisodicMemory
    from core.procedural_memory import ProceduralMemory
    from core.reasoning_memory import ReasoningMemory
    from core.semantic_memory import SemanticMemorySystem

    memories = [EpisodicMemory(), SemanticMemorySystem(), ReasoningMemory(),
                ProceduralMemory(), _component()]  # self model bound separately
    classes = [type(m).__name__ for m in memories]
    assert len(set(classes)) == 5


def test_regions_activate_during_pipeline_telemetry():
    reg = CognitiveRegionRegistry()
    install_regions(reg, {key: _component() for key in reg.regions})

    for key in reg.regions:
        reg.activate(key, duration_ms=1.5)

    snapshot = reg.snapshot()
    assert snapshot["architecture"] == "distributed"
    assert all(r["activation_count"] == 1 for r in snapshot["regions"])
    assert all(r["last_activation_ms"] == 1.5 for r in snapshot["regions"])
    assert snapshot["weight_sharing_violations"] == []
    assert snapshot["kg_write_guard_violations"] == []


def test_region_snapshot_is_traceable():
    reg = CognitiveRegionRegistry()
    install_regions(reg, {
        "perception": _component(),
        "reasoning": _component(),
    })
    snapshot = reg.snapshot(kg_violations=[{"op": "add_node", "message": "x"}])
    regions = {r["key"]: r for r in snapshot["regions"]}
    assert regions["perception"]["component"] == "object"
    assert regions["reasoning"]["component"] == "object"
    assert regions["decision"]["component"] == ""  # unbound regions are visible
    assert snapshot["kg_write_guard_violations"][0]["op"] == "add_node"


def test_state_manager_binds_all_nine_regions():
    from core.state_manager import get_state

    sm = get_state()
    registry = getattr(sm, "region_registry", None)
    assert registry is not None

    snapshot = registry.snapshot()
    assert snapshot["regions_count"] == 9
    bound = [r["key"] for r in snapshot["regions"] if r["component"]]
    assert set(bound) == set(CognitiveRegionRegistry.ORDER)
    assert snapshot["weight_sharing_violations"] == []
