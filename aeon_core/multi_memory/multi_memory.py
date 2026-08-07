from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Any, Optional


class MemoryType(Enum):
    SEMANTIC = "semantic"
    EPISODIC = "episodic"
    PROCEDURAL = "procedural"
    CAUSAL = "causal"
    SELF = "self"


@dataclass
class MemoryEntry:
    entry_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    memory_type: MemoryType = MemoryType.SEMANTIC
    content: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    confidence: float = 0.5
    importance: float = 0.5
    access_count: int = 0

    def to_dict(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "memory_type": self.memory_type.value,
            "content": dict(self.content),
            "context": dict(self.context),
            "timestamp": self.timestamp,
            "confidence": self.confidence,
            "importance": self.importance,
            "access_count": self.access_count,
        }


class MultiMemory:

    def __init__(self, max_per_type: int = 2000):
        self.entries: dict[str, MemoryEntry] = {}
        self.max_per_type = max_per_type
        self._indexes: dict[MemoryType, list[str]] = {
            mt: [] for mt in MemoryType
        }

    def store(self, memory_type: MemoryType, content: dict, context: dict = None,
              confidence: float = 0.5, importance: float = 0.5) -> MemoryEntry:
        entry = MemoryEntry(
            memory_type=memory_type,
            content=content,
            context=context or {},
            confidence=confidence,
            importance=importance,
        )
        self.entries[entry.entry_id] = entry
        self._indexes[memory_type].append(entry.entry_id)
        if len(self._indexes[memory_type]) > self.max_per_type:
            oldest = self._indexes[memory_type].pop(0)
            self.entries.pop(oldest, None)
        return entry

    def retrieve(self, memory_type: MemoryType, query: dict = None,
                 top_k: int = 10) -> list[MemoryEntry]:
        ids = self._indexes.get(memory_type, [])
        results = []
        for eid in ids[-self.max_per_type:]:
            entry = self.entries.get(eid)
            if not entry:
                continue
            if query:
                match = True
                for k, v in query.items():
                    if k in entry.content and entry.content[k] != v:
                        match = False
                        break
                if not match:
                    continue
            entry.access_count += 1
            results.append(entry)
        results.sort(key=lambda x: x.importance * x.confidence, reverse=True)
        return results[:top_k]

    def retrieve_all(self, memory_type: MemoryType) -> list[MemoryEntry]:
        ids = self._indexes.get(memory_type, [])
        return [self.entries[eid] for eid in ids if eid in self.entries]

    def recall(self, entry_id: str) -> Optional[MemoryEntry]:
        entry = self.entries.get(entry_id)
        if entry:
            entry.access_count += 1
        return entry

    def forget(self, entry_id: str):
        entry = self.entries.pop(entry_id, None)
        if entry:
            ids = self._indexes.get(entry.memory_type, [])
            if entry_id in ids:
                ids.remove(entry_id)

    def consolidate(self, threshold_importance: float = 0.3):
        for mt in MemoryType:
            ids = list(self._indexes.get(mt, []))
            for eid in ids:
                entry = self.entries.get(eid)
                if entry and entry.importance < threshold_importance and entry.access_count < 2:
                    self.forget(eid)

    def search(self, query_text: str, top_k: int = 5) -> list[MemoryEntry]:
        qlower = query_text.lower()
        scored = []
        for entry in self.entries.values():
            score = 0.0
            for k, v in entry.content.items():
                if isinstance(v, str) and qlower in v.lower():
                    score += 0.3
                if isinstance(v, (int, float)) and isinstance(qlower, (int, float)):
                    if v == qlower:
                        score += 0.5
            if score > 0:
                scored.append((entry, score * entry.importance))
        scored.sort(key=lambda x: x[1], reverse=True)
        return [e for e, _ in scored[:top_k]]

    def stats(self) -> dict:
        counts = {mt.value: len(self._indexes[mt]) for mt in MemoryType}
        total = sum(counts.values())
        avg_confidence = (
            sum(e.confidence for e in self.entries.values()) / max(len(self.entries), 1)
        )
        return {
            "total_entries": total,
            "by_type": counts,
            "avg_confidence": round(avg_confidence, 4),
            "total_accesses": sum(e.access_count for e in self.entries.values()),
        }
