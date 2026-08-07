from __future__ import annotations
import time
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from .causal_model import CausalModel, CausalRelation
from .scenario import ChangedVariable


class WorldModel:

    def __init__(self, causal_model: Optional[CausalModel] = None):
        self.entities: dict[str, CognitiveObject] = {}
        self.causal = causal_model or CausalModel()
        self.temporal_dynamics: dict[str, list[dict]] = {}
        self.last_update: float = time.time()

    def add_entity(self, obj: CognitiveObject):
        self.entities[obj.object_id] = obj

    def update_entity(self, object_id: str, **properties):
        obj = self.entities.get(object_id)
        if not obj:
            return
        for key, value in properties.items():
            if hasattr(obj, key):
                setattr(obj, key, value)
        self._record_temporal(object_id, properties)

    def remove_entity(self, object_id: str):
        self.entities.pop(object_id, None)

    def get_entity(self, object_id: str) -> Optional[CognitiveObject]:
        return self.entities.get(object_id)

    def get_state(self) -> dict:
        return {
            "entity_count": len(self.entities),
            "entities": [e.to_dict() for e in self.entities.values()],
            "causal_stats": self.causal.stats(),
            "last_update": self.last_update,
        }

    def sync_from_graph(self, graph: KnowledgeGraph, objects: dict[str, CognitiveObject]):
        for oid, obj in objects.items():
            self.entities[oid] = obj
        self.last_update = time.time()

    def learn_causal_relation(
        self,
        cause_id: str,
        effect_id: str,
        weight: float = 0.5,
        confidence: float = 0.5,
    ) -> CausalRelation:
        existing = [
            r for r in self.causal.relations.values()
            if r.cause_id == cause_id and r.effect_id == effect_id
        ]
        if existing:
            rel = existing[0]
            rel.observation_count += 1
            rel.weight = (rel.weight * 0.7) + (weight * 0.3)
            rel.confidence = min(1.0, rel.confidence + 0.05)
            rel.updated = time.time()
            return rel

        rel = CausalRelation(
            cause_id=cause_id,
            effect_id=effect_id,
            weight=weight,
            confidence=confidence,
            observation_count=1,
        )
        self.causal.add_relation(rel)
        return rel

    def _record_temporal(self, entity_id: str, properties: dict):
        if entity_id not in self.temporal_dynamics:
            self.temporal_dynamics[entity_id] = []
        self.temporal_dynamics[entity_id].append({
            "timestamp": time.time(),
            "properties": dict(properties),
        })
        if len(self.temporal_dynamics[entity_id]) > 100:
            self.temporal_dynamics[entity_id].pop(0)

    def get_temporal_history(self, entity_id: str) -> list[dict]:
        return self.temporal_dynamics.get(entity_id, [])

    def predict_change(self, entity_id: str, property_name: str, delta: float) -> list[dict]:
        changes = self.causal.propagate_change(entity_id, delta)
        for c in changes:
            c["timestamp"] = time.time()
        return changes

    def find_causal_relation(self, entity_id: str) -> dict:
        return self.causal.distinguish_causal(entity_id)

    def stats(self) -> dict:
        return {
            "entities": len(self.entities),
            "causal_relations": self.causal.stats()["total_relations"],
            "temporal_tracked": len(self.temporal_dynamics),
            "last_update": self.last_update,
        }

    def to_dict(self) -> dict:
        return {
            "entity_ids": list(self.entities.keys()),
            "causal": self.causal.to_dict(),
            "temporal_dynamics": {
                eid: hist[-10:]
                for eid, hist in self.temporal_dynamics.items()
            },
            "last_update": self.last_update,
        }
