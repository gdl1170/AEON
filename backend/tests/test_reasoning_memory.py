import sys
sys.path.insert(0, '.')

import time

import pytest

from core.reasoning_memory import ReasoningMemory, ReasoningEntry


def test_record_and_get():
    rm = ReasoningMemory()
    rm.record("Python", "Python è un linguaggio interpretato", kind="inference",
              confidence=0.6, source="doc.md")
    rm.record("Python", "Python supporta OOP", kind="deduction", confidence=0.7)
    rm.record("CPU", "La cache migliora le prestazioni", kind="verification")

    entries = rm.get("Python")
    assert len(entries) == 2
    assert all(e.concept.lower() == "python" for e in entries)
    assert entries[0].updated_at >= entries[1].updated_at
    assert rm.count() == 3
    assert rm.count_for("python") == 2


def test_verify():
    rm = ReasoningMemory()
    e = rm.record("Python", "contenuto", kind="hypothesis", confidence=0.3)
    assert e.verified is False
    assert rm.verify(e.id) is True
    assert rm.by_id(e.id).verified is True
    stats = rm.stats()
    assert stats["verified"] == 1
    assert stats["kinds"]["hypothesis"] == 1


def test_persistence_roundtrip():
    rm = ReasoningMemory()
    rm.record("Python", "ragionamento 1", kind="inference", source="a.md")
    rm.record("CPU", "ragionamento 2", kind="verification")
    data = rm.to_dict()

    restored = ReasoningMemory.from_dict(data)
    assert restored.count() == 2
    assert restored.count_for("Python") == 1
    e = restored.get("Python")[0]
    assert e.kind == "inference"
    assert e.source == "a.md"

    empty = ReasoningMemory.from_dict(None)
    assert empty.count() == 0


def test_recall_kind_rejected():
    # Retrieval events are conversation events (EpisodicMemory), not
    # reasoning artifacts (architecture: separation of learning/response).
    rm = ReasoningMemory()
    with pytest.raises(ValueError):
        rm.record("CPU", "richiamato", kind="recall")


def test_trim():
    rm = ReasoningMemory(max_entries=5)
    for i in range(10):
        rm.record(f"Concept{i}", f"ragionamento {i}")
    assert rm.count() == 5


def test_stats_empty():
    rm = ReasoningMemory()
    stats = rm.stats()
    assert stats["total"] == 0
    assert stats["kinds"] == {}
