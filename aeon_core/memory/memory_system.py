from __future__ import annotations

import time
from typing import Dict, List, Optional

from aeon_core.cognitive_object import CognitiveObject, EvolutionEvent


class WorkingMemory:
    def __init__(self, capacity: int = 100):
        self._items: Dict[str, CognitiveObject] = {}
        self._capacity = capacity

    def store(self, obj: CognitiveObject) -> None:
        obj.touch()
        self._items[obj.id] = obj
        if len(self._items) > self._capacity:
            self._evict()

    def get(self, obj_id: str) -> Optional[CognitiveObject]:
        obj = self._items.get(obj_id)
        if obj:
            obj.touch()
        return obj

    def get_by_concept(self, concept: str) -> Optional[CognitiveObject]:
        for obj in self._items.values():
            if obj.concept == concept:
                obj.touch()
                return obj
        return None

    def remove(self, obj_id: str) -> None:
        self._items.pop(obj_id, None)

    def get_all(self) -> List[CognitiveObject]:
        return list(self._items.values())

    def size(self) -> int:
        return len(self._items)

    def _evict(self) -> None:
        scored = sorted(self._items.values(), key=lambda o: o.importance * o.confidence)
        self._items.pop(scored[0].id, None)


class SemanticMemory:
    PROMOTION_THRESHOLD = 0.6

    def __init__(self):
        self._items: Dict[str, CognitiveObject] = {}

    def store(self, obj: CognitiveObject) -> None:
        obj.touch()
        self._items[obj.id] = obj

    def get(self, obj_id: str) -> Optional[CognitiveObject]:
        obj = self._items.get(obj_id)
        if obj:
            obj.touch()
        return obj

    def get_by_concept(self, concept: str) -> Optional[CognitiveObject]:
        for obj in self._items.values():
            if obj.concept == concept:
                obj.touch()
                return obj
        return None

    def get_all(self) -> List[CognitiveObject]:
        return list(self._items.values())

    def size(self) -> int:
        return len(self._items)

    def decay(self, threshold: float = 0.1, max_age_days: float = 30) -> int:
        now = time.time()
        max_age = max_age_days * 86400
        to_remove = [o.id for o in self._items.values()
                     if o.importance < threshold and (now - o.last_access) > max_age]
        for oid in to_remove:
            self._items.pop(oid, None)
        return len(to_remove)


class EpisodicMemory:
    def __init__(self, capacity: int = 1000):
        self._episodes: List[CognitiveObject] = []
        self._capacity = capacity

    def store(self, obj: CognitiveObject) -> None:
        obj.touch()
        self._episodes.append(obj)
        if len(self._episodes) > self._capacity:
            self._episodes.pop(0)

    def get_all(self) -> List[CognitiveObject]:
        return list(self._episodes)

    def query(self, start_time: float, end_time: float) -> List[CognitiveObject]:
        return [o for o in self._episodes if start_time <= o.creation_time <= end_time]

    def size(self) -> int:
        return len(self._episodes)


class MemorySystem:
    def __init__(self, working: WorkingMemory, semantic: SemanticMemory, episodic: EpisodicMemory):
        self.working = working
        self.semantic = semantic
        self.episodic = episodic

    def store(self, obj: CognitiveObject) -> None:
        self.episodic.store(obj)
        if obj.confidence >= SemanticMemory.PROMOTION_THRESHOLD:
            self.semantic.store(obj)
        else:
            self.working.store(obj)

    def retrieve(self, concept: str) -> Optional[CognitiveObject]:
        obj = self.semantic.get_by_concept(concept)
        if obj:
            return obj
        return self.working.get_by_concept(concept)

    def retrieve_all(self) -> List[CognitiveObject]:
        return list(dict.fromkeys(self.semantic.get_all() + self.working.get_all()))

    def decay(self) -> int:
        return self.semantic.decay()

    def statistics(self) -> dict:
        return {
            "working": self.working.size(),
            "semantic": self.semantic.size(),
            "episodic": self.episodic.size(),
        }
