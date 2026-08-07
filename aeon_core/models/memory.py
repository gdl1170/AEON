from __future__ import annotations
import time
import heapq
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional
from .cognitive_object import CognitiveObject


class MemoryLevel(Enum):
    WORKING = "working"
    SEMANTIC = "semantic"
    EPISODIC = "episodic"


@dataclass
class MemoryItem:
    object_id: str
    level: MemoryLevel
    confidence: float
    importance: float
    access_count: int = 0
    created: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)

    def touch(self):
        self.access_count += 1
        self.last_accessed = time.time()


@dataclass
class Memory:
    working: dict[str, MemoryItem] = field(default_factory=dict)
    semantic: dict[str, MemoryItem] = field(default_factory=dict)
    episodic: dict[str, MemoryItem] = field(default_factory=dict)

    working_capacity: int = 100
    semantic_capacity: int = 10000
    episodic_capacity: int = 1000

    def store(self, object_id: str, level: MemoryLevel, confidence: float = 0.5, importance: float = 0.5):
        item = MemoryItem(
            object_id=object_id,
            level=level,
            confidence=confidence,
            importance=importance,
        )
        if level == MemoryLevel.WORKING:
            if len(self.working) >= self.working_capacity:
                self._evict_lru(MemoryLevel.WORKING)
            self.working[object_id] = item
        elif level == MemoryLevel.SEMANTIC:
            if len(self.semantic) >= self.semantic_capacity:
                self._evict_low_importance(MemoryLevel.SEMANTIC)
            self.semantic[object_id] = item
        elif level == MemoryLevel.EPISODIC:
            if len(self.episodic) >= self.episodic_capacity:
                self._evict_fifo(MemoryLevel.EPISODIC)
            self.episodic[object_id] = item

    def retrieve(self, object_id: str, level: Optional[MemoryLevel] = None) -> Optional[MemoryItem]:
        stores = self._stores_for_level(level)
        for store in stores:
            item = store.get(object_id)
            if item:
                item.touch()
                return item
        return None

    def search(self, level: Optional[MemoryLevel] = None, min_confidence: float = 0.0, top_k: int = 10) -> list[MemoryItem]:
        candidates = []
        stores = self._stores_for_level(level)
        for store in stores:
            for item in store.values():
                if item.confidence >= min_confidence:
                    candidates.append(item)
        scored = sorted(candidates, key=lambda x: x.confidence * x.importance, reverse=True)
        return scored[:top_k]

    def promote(self, object_id: str, from_level: MemoryLevel, to_level: MemoryLevel):
        item = self.retrieve(object_id, from_level)
        if item:
            self.store(object_id, to_level, item.confidence, item.importance)
            self._remove(object_id, from_level)

    def update_confidence(self, object_id: str, confidence: float):
        for store in [self.working, self.semantic, self.episodic]:
            if object_id in store:
                store[object_id].confidence = confidence
                break

    def _stores_for_level(self, level: Optional[MemoryLevel]) -> list[dict]:
        if level == MemoryLevel.WORKING:
            return [self.working]
        elif level == MemoryLevel.SEMANTIC:
            return [self.semantic]
        elif level == MemoryLevel.EPISODIC:
            return [self.episodic]
        return [self.working, self.semantic, self.episodic]

    def _remove(self, object_id: str, level: MemoryLevel):
        store = {
            MemoryLevel.WORKING: self.working,
            MemoryLevel.SEMANTIC: self.semantic,
            MemoryLevel.EPISODIC: self.episodic,
        }[level]
        store.pop(object_id, None)

    def _evict_lru(self, level: MemoryLevel):
        store = {
            MemoryLevel.WORKING: self.working,
            MemoryLevel.SEMANTIC: self.semantic,
            MemoryLevel.EPISODIC: self.episodic,
        }[level]
        if store:
            oldest = min(store.keys(), key=lambda k: store[k].last_accessed)
            del store[oldest]

    def _evict_fifo(self, level: MemoryLevel):
        store = {
            MemoryLevel.WORKING: self.working,
            MemoryLevel.SEMANTIC: self.semantic,
            MemoryLevel.EPISODIC: self.episodic,
        }[level]
        if store:
            oldest = min(store.keys(), key=lambda k: store[k].created)
            del store[oldest]

    def _evict_low_importance(self, level: MemoryLevel, threshold: float = 0.1):
        store = {
            MemoryLevel.WORKING: self.working,
            MemoryLevel.SEMANTIC: self.semantic,
            MemoryLevel.EPISODIC: self.episodic,
        }[level]
        candidates = [(item.importance, oid) for oid, item in store.items()]
        if candidates:
            heapq.heapify(candidates)
            _, lowest_oid = heapq.heappop(candidates)
            del store[lowest_oid]

    def clear_working(self):
        self.working.clear()

    def stats(self) -> dict:
        return {
            "working": len(self.working),
            "semantic": len(self.semantic),
            "episodic": len(self.episodic),
        }

    def to_dict(self) -> dict:
        def _serialize_items(items: dict) -> dict:
            return {
                oid: {
                    "object_id": item.object_id,
                    "level": item.level.value,
                    "confidence": item.confidence,
                    "importance": item.importance,
                    "access_count": item.access_count,
                    "created": item.created,
                    "last_accessed": item.last_accessed,
                }
                for oid, item in items.items()
            }
        return {
            "working": _serialize_items(self.working),
            "semantic": _serialize_items(self.semantic),
            "episodic": _serialize_items(self.episodic),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Memory:
        mem = cls()
        for level_name in ["working", "semantic", "episodic"]:
            store = getattr(mem, level_name)
            for oid, item_data in data.get(level_name, {}).items():
                store[oid] = MemoryItem(
                    object_id=item_data["object_id"],
                    level=MemoryLevel(item_data["level"]),
                    confidence=item_data["confidence"],
                    importance=item_data["importance"],
                    access_count=item_data.get("access_count", 0),
                    created=item_data.get("created", time.time()),
                    last_accessed=item_data.get("last_accessed", time.time()),
                )
        return mem
