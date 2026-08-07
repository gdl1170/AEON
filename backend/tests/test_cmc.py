from __future__ import annotations

import time
import numpy as np
from core.cognitive_memory_controller import CognitiveMemoryController
from models.cmc_models import (
    CMCMetrics, ConflictRecord, ConflictResolutionType, KnowledgeGapResult,
    KnowledgeOperation, KnowledgeStatus, MemoryEntry, MemoryType,
    SourceProvenance, ValidationResult, WorkingMemorySlot,
)


def _make_cmc():
    memory = type("M", (), {
        "retrieve": lambda *a, **kw: [],
        "consolidated": type("C", (), {"add": lambda *a, **kw: None})(),
        "ephemeral": type("E", (), {"add": lambda *a, **kw: None})(),
    })()
    ontology = type("O", (), {
        "extract_entities": lambda *a, **kw: [],
        "find_node": lambda *a, **kw: None,
    })()
    procedural = type("P", (), {
        "search": lambda *a, **kw: [],
        "get_statistics": lambda: {},
    })()
    experience = type("X", (), {
        "record_experience": lambda *a, **kw: None,
        "get_state": lambda: {},
    })()
    validation = type("V", (), {
        "register_knowledge": lambda *a, **kw: None,
        "get_state": lambda: {},
    })()
    embed_fn = lambda x: np.zeros(384)
    return CognitiveMemoryController(memory, ontology, procedural, experience, validation, embed_fn)


def test_cmc_creation():
    cmc = _make_cmc()
    assert cmc.metrics.total_entries == 0
    assert cmc.metrics.query_count == 0


def test_store_semantic():
    cmc = _make_cmc()
    entry = cmc.store("Gravity is a fundamental force", MemoryType.SEMANTIC, 0.8, 0.7)
    assert entry.content == "Gravity is a fundamental force"
    assert entry.memory_type == MemoryType.SEMANTIC
    assert entry.status == KnowledgeStatus.UNCERTAIN
    assert cmc.metrics.semantic_count == 1


def test_store_episodic():
    cmc = _make_cmc()
    entry = cmc.store("User asked about quantum physics", MemoryType.EPISODIC, 0.6, 0.5,
                       source_type="conversation")
    assert entry.memory_type == MemoryType.EPISODIC
    assert entry.source.source_type == "conversation"


def test_store_concept():
    cmc = _make_cmc()
    entry = cmc.store("Quantum Entanglement", MemoryType.CONCEPT, 0.9, 0.8)
    assert entry.memory_type == MemoryType.CONCEPT
    assert cmc.metrics.concept_count == 1


def test_retrieve():
    cmc = _make_cmc()
    cmc.store("Machine learning algorithms", MemoryType.SEMANTIC, 0.8, 0.7)
    cmc.store("Deep neural networks", MemoryType.SEMANTIC, 0.9, 0.8)
    results = cmc.retrieve("machine learning", top_k=5)
    assert len(results) >= 1


def test_working_memory():
    cmc = _make_cmc()
    sid = cmc.working_set("Temporary reasoning context", "problem solving", 0.7)
    assert sid is not None
    slot = cmc.working_get(sid)
    assert slot is not None
    assert slot["content"] == "Temporary reasoning context"
    all_slots = cmc.working_list()
    assert len(all_slots) == 1
    cleared = cmc.working_clear()
    assert cleared == 1
    assert len(cmc.working_list()) == 0


def test_working_ttl_expiry():
    cmc = _make_cmc()
    sid = cmc.working_set("Expiring content", "test", 0.5, ttl=0.0)
    import time as _time
    _time.sleep(0.01)
    slot = cmc.working_get(sid)
    assert slot is None


def test_query_no_memory():
    cmc = _make_cmc()
    emb = np.zeros(384)
    result = cmc.query("unknown topic", emb)
    assert result["knowledge_score"] == 0.0
    assert result["needs_external_retrieval"] is True
    assert result["gap_analysis"] is not None


def test_query_with_memory():
    cmc = _make_cmc()
    cmc.store("Quantum mechanics describes nature at atomic scale", MemoryType.SEMANTIC, 0.9, 0.8)
    cmc.store("Quantum entanglement is a physical phenomenon", MemoryType.SEMANTIC, 0.85, 0.7)
    emb = np.zeros(384)
    result = cmc.query("quantum mechanics", emb)
    assert result["query_id"] is not None


def test_gap_detection():
    cmc = _make_cmc()
    gap = cmc.detect_gaps("unknown concept XZ123", np.zeros(384))
    assert gap is not None
    assert isinstance(gap, KnowledgeGapResult)
    assert gap.knowledge_score < 0.6


def test_validate_confirm():
    cmc = _make_cmc()
    cmc.store("Established knowledge", MemoryType.SEMANTIC, 0.5, 0.5)
    result = cmc.validate("New unrelated knowledge", "research", 0.8)
    assert result.operation in (KnowledgeOperation.CONFIRM, KnowledgeOperation.CREATE_HYPOTHESIS)


def test_conflict_detection():
    cmc = _make_cmc()
    cmc.store("The sky is blue", MemoryType.SEMANTIC, 0.9, 0.8)
    result = cmc.validate("The sky is not blue", "observation", 0.9)
    assert len(result.conflicts) > 0 or result.operation == KnowledgeOperation.CREATE_HYPOTHESIS


def test_resolve_conflict():
    cmc = _make_cmc()
    cmc.store("Version A knowledge", MemoryType.SEMANTIC, 0.8, 0.7)
    result = cmc.validate("Version B not knowledge", "experiment", 0.9)
    if result.conflicts:
        cid = result.conflicts[0].conflict_id
        ok = cmc.resolve_conflict(cid, ConflictResolutionType.KEEP_EXISTING)
        assert ok is True
        conflicts = cmc.get_conflicts(unresolved_only=True)
        assert len(conflicts) == 0


def test_consolidate():
    cmc = _make_cmc()
    entry = cmc.store("Important knowledge", MemoryType.SEMANTIC, 0.9, 0.9)
    entry.access_count = 10
    result = cmc.consolidate(0.3)
    assert "promoted" in result
    assert "total" in result


def test_forget():
    cmc = _make_cmc()
    cmc.store("Low importance knowledge", MemoryType.SEMANTIC, 0.1, 0.05)
    result = cmc.forget(threshold=0.1)
    assert isinstance(result, dict)


def test_decay():
    cmc = _make_cmc()
    entry = cmc.store("Aging knowledge", MemoryType.SEMANTIC, 0.8, 0.8)
    entry.last_accessed = time.time() - 86400 * 10
    affected = cmc.decay_step()
    assert affected >= 1


def test_provenance():
    cmc = _make_cmc()
    entry = cmc.store("Knowledge with source", MemoryType.SEMANTIC, 0.8, 0.7,
                       source_type="document", source_location="/path/to/doc")
    trace = cmc.trace_source(entry.entry_id)
    assert trace is not None
    assert "provenance_chain" in trace
    assert len(trace["provenance_chain"]) >= 1


def test_get_history():
    cmc = _make_cmc()
    cmc.store("Test knowledge", MemoryType.SEMANTIC, 0.5, 0.5)
    cmc.query("test", np.zeros(384))
    history = cmc.get_history(10)
    assert len(history) >= 2


def test_update_entry():
    cmc = _make_cmc()
    entry = cmc.store("Original content", MemoryType.SEMANTIC, 0.5, 0.5)
    ok = cmc.update(entry.entry_id, content="Updated content", confidence=0.9, status=KnowledgeStatus.VALIDATED)
    assert ok is True
    results = cmc.retrieve("updated", top_k=5)
    assert any("Updated content" in r["content"] for r in results)


def test_activate():
    cmc = _make_cmc()
    cmc.store("Active memory test", MemoryType.SEMANTIC, 0.8, 0.7)
    activated = cmc.activate("active memory", np.zeros(384), top_k=5)
    assert len(activated) >= 1


def test_evaluate_knowledge_sufficiency():
    cmc = _make_cmc()
    activated = [{"confidence": 0.9, "relevance": 0.8}, {"confidence": 0.7, "relevance": 0.6}]
    score = cmc._evaluate_knowledge_sufficiency("test", np.zeros(384), activated, {})
    assert score > 0.0


def test_memory_types():
    assert MemoryType.WORKING.value == "working"
    assert MemoryType.EPISODIC.value == "episodic"
    assert MemoryType.SEMANTIC.value == "semantic"
    assert MemoryType.PROCEDURAL.value == "procedural"
    assert MemoryType.CONCEPT.value == "concept"


def test_knowledge_statuses():
    assert KnowledgeStatus.VALIDATED.value == "validated"
    assert KnowledgeStatus.HYPOTHESIS.value == "hypothesis"
    assert KnowledgeStatus.UNCERTAIN.value == "uncertain"
    assert KnowledgeStatus.DEPRECATED.value == "deprecated"
    assert KnowledgeStatus.CONTRADICTED.value == "contradicted"


def test_conflict_resolution_types():
    assert ConflictResolutionType.KEEP_EXISTING.value == "keep_existing"
    assert ConflictResolutionType.OVERWRITE.value == "overwrite"
    assert ConflictResolutionType.MERGE.value == "merge"
    assert ConflictResolutionType.CREATE_HYPOTHESIS.value == "create_hypothesis"


def test_metrics_model():
    m = CMCMetrics()
    m.query_count = 100
    m.memory_first_hits = 75
    d = m.to_dict()
    assert d["query_count"] == 100
    assert d["memory_first_hits"] == 75
    assert d["hit_rate"] == 0.0


def test_source_provenance():
    prov = SourceProvenance(source_id="src_1", source_type="document",
                             original_location="/doc.txt", reliability=0.8)
    d = prov.to_dict()
    assert d["source_id"] == "src_1"
    assert d["source_type"] == "document"


def test_conflict_record():
    cr = ConflictRecord(
        conflict_id="c1",
        entry_a_id="a1",
        entry_a_content="Earth is flat",
        entry_b_id="b1",
        entry_b_content="Earth is round",
        conflict_reason="Contradictory shape claims",
    )
    d = cr.to_dict()
    assert d["resolution"] is None
    cr.resolution = ConflictResolutionType.PREFER_HIGHER_CONFIDENCE
    cr.resolved_at = time.time()
    d2 = cr.to_dict()
    assert d2["resolution"] == "prefer_higher_confidence"


def test_get_memory_summary():
    cmc = _make_cmc()
    cmc.store("Test", MemoryType.SEMANTIC, 0.5, 0.5)
    summary = cmc.get_memory_summary()
    assert "working_memory" in summary
    assert "semantic_memory" in summary
    assert summary["semantic_memory"] >= 1


def test_retrieve_by_confidence():
    cmc = _make_cmc()
    cmc.store("High confidence", MemoryType.SEMANTIC, 0.9, 0.8)
    cmc.store("Low confidence", MemoryType.SEMANTIC, 0.1, 0.05)
    all_results = cmc.retrieve("confidence", top_k=5, min_confidence=0.0)
    high_only = cmc.retrieve("confidence", top_k=5, min_confidence=0.5)
    assert len(high_only) < len(all_results) or len(high_only) == 1
