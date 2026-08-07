from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional
from .cognitive_object import CognitiveObject


@dataclass
class Workspace:
    active_ids: set[str] = field(default_factory=set)
    activation_scores: dict[str, float] = field(default_factory=dict)
    capacity: int = 20
    decay_rate: float = 0.05

    def load(self, object_id: str, score: float = 1.0):
        self.active_ids.add(object_id)
        self.activation_scores[object_id] = min(1.0, self.activation_scores.get(object_id, 0) + score)
        if len(self.active_ids) > self.capacity:
            self._evict_lowest()

    def focus(self, object_ids: list[str]):
        for oid in object_ids:
            self.load(oid, 1.5)
        for oid in list(self.active_ids):
            if oid not in object_ids:
                self.activation_scores[oid] = self.activation_scores.get(oid, 0) - 0.3

    def get_active(self, objects: dict[str, CognitiveObject], min_score: float = 0.1) -> list[CognitiveObject]:
        result = []
        for oid in list(self.active_ids):
            score = self.activation_scores.get(oid, 0)
            if score >= min_score and oid in objects:
                result.append(objects[oid])
        return result

    def get_activation(self, object_id: str) -> float:
        return self.activation_scores.get(object_id, 0.0)

    def tick_decay(self):
        to_remove = []
        for oid, score in self.activation_scores.items():
            self.activation_scores[oid] = max(0, score - self.decay_rate)
            if self.activation_scores[oid] <= 0:
                to_remove.append(oid)
        for oid in to_remove:
            self.active_ids.discard(oid)
            del self.activation_scores[oid]

    def clear(self):
        self.active_ids.clear()
        self.activation_scores.clear()

    def _evict_lowest(self):
        if not self.active_ids:
            return
        lowest = min(self.active_ids, key=lambda oid: self.activation_scores.get(oid, 0))
        self.active_ids.discard(lowest)
        self.activation_scores.pop(lowest, None)

    def stats(self) -> dict:
        return {
            "active_count": len(self.active_ids),
            "capacity": self.capacity,
            "top_activations": sorted(self.activation_scores.items(), key=lambda x: x[1], reverse=True)[:5],
        }

    def to_dict(self) -> dict:
        return {
            "active_ids": list(self.active_ids),
            "activation_scores": dict(self.activation_scores),
            "capacity": self.capacity,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Workspace:
        ws = cls(capacity=data.get("capacity", 20))
        ws.active_ids = set(data.get("active_ids", []))
        ws.activation_scores = {k: float(v) for k, v in data.get("activation_scores", {}).items()}
        return ws
