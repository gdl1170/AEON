from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CausalRelation:
    relation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    cause_id: str = ""
    effect_id: str = ""
    weight: float = 0.5
    evidence_strength: float = 0.5
    is_causal: bool = True
    observation_count: int = 0
    confidence: float = 0.5
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "relation_id": self.relation_id,
            "cause_id": self.cause_id,
            "effect_id": self.effect_id,
            "weight": self.weight,
            "evidence_strength": self.evidence_strength,
            "is_causal": self.is_causal,
            "observation_count": self.observation_count,
            "confidence": self.confidence,
            "created": self.created,
            "updated": self.updated,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CausalRelation:
        return cls(
            relation_id=data.get("relation_id", uuid.uuid4().hex[:12]),
            cause_id=data["cause_id"],
            effect_id=data["effect_id"],
            weight=data.get("weight", 0.5),
            evidence_strength=data.get("evidence_strength", 0.5),
            is_causal=data.get("is_causal", True),
            observation_count=data.get("observation_count", 0),
            confidence=data.get("confidence", 0.5),
            created=data.get("created", time.time()),
            updated=data.get("updated", time.time()),
        )


class CausalModel:

    def __init__(self):
        self.relations: dict[str, CausalRelation] = {}
        self.correlation_cache: dict[str, list[tuple[str, float]]] = {}

    def add_relation(self, relation: CausalRelation):
        self.relations[relation.relation_id] = relation

    def get_relation(self, relation_id: str) -> Optional[CausalRelation]:
        return self.relations.get(relation_id)

    def remove_relation(self, relation_id: str):
        self.relations.pop(relation_id, None)

    def find_causes(self, entity_id: str) -> list[CausalRelation]:
        return [r for r in self.relations.values() if r.effect_id == entity_id]

    def find_effects(self, entity_id: str) -> list[CausalRelation]:
        return [r for r in self.relations.values() if r.cause_id == entity_id]

    def find_causal_chain(self, start_id: str, max_depth: int = 3) -> list[list[CausalRelation]]:
        chains = []

        def _dfs(current_id: str, path: list[CausalRelation], depth: int):
            if depth > max_depth:
                return
            effects = self.find_effects(current_id)
            if not effects:
                if path:
                    chains.append(list(path))
                return
            for e in effects:
                if e not in path:
                    path.append(e)
                    _dfs(e.effect_id, path, depth + 1)
                    path.pop()

        _dfs(start_id, [], 0)
        return chains

    def record_correlation(self, entity_a: str, entity_b: str, strength: float):
        if entity_a not in self.correlation_cache:
            self.correlation_cache[entity_a] = []
        existing = [t for t in self.correlation_cache[entity_a] if t[0] == entity_b]
        if existing:
            self.correlation_cache[entity_a].remove(existing[0])
        self.correlation_cache[entity_a].append((entity_b, strength))

    def get_correlations(self, entity_id: str) -> list[tuple[str, float]]:
        return self.correlation_cache.get(entity_id, [])

    def distinguish_causal(self, entity_id: str) -> dict:
        correlations = self.get_correlations(entity_id)
        causal_relations = self.find_effects(entity_id) + self.find_causes(entity_id)
        causal_ids = {r.cause_id for r in self.find_causes(entity_id)}
        causal_ids.update(r.effect_id for r in self.find_effects(entity_id))

        return {
            "entity_id": entity_id,
            "correlated": [(eid, s) for eid, s in correlations if eid not in causal_ids],
            "causal": [(r.cause_id, r.effect_id, r.weight) for r in causal_relations],
            "correlation_count": len(correlations),
            "causal_count": len(causal_relations),
        }

    def propagate_change(
        self,
        start_entity: str,
        initial_delta: float,
        max_depth: int = 3,
    ) -> list[dict]:
        effects = []
        visited = set()

        def _propagate(eid: str, delta: float, depth: int, chain: list[str]):
            if eid in visited or depth > max_depth:
                return
            visited.add(eid)
            for rel in self.find_effects(eid):
                propagated_delta = delta * rel.weight * rel.confidence
                effects.append({
                    "cause": eid,
                    "effect": rel.effect_id,
                    "delta": propagated_delta,
                    "chain": chain + [rel.effect_id],
                    "depth": depth + 1,
                    "confidence": rel.confidence * rel.weight,
                })
                _propagate(rel.effect_id, propagated_delta, depth + 1, chain + [rel.effect_id])

        _propagate(start_entity, initial_delta, 0, [start_entity])
        return effects

    def revise_on_error(self, prediction_error: float):
        alpha = min(0.1, prediction_error * 0.5)
        for rel in self.relations.values():
            if prediction_error > 0.3:
                rel.weight *= (1.0 - alpha)
                rel.confidence *= (1.0 - alpha * 0.5)
            rel.confidence = max(0.1, min(1.0, rel.confidence))
            rel.weight = max(0.0, min(1.0, rel.weight))

    def stats(self) -> dict:
        causal_count = sum(1 for r in self.relations.values() if r.is_causal)
        correl_count = sum(1 for r in self.relations.values() if not r.is_causal)
        return {
            "total_relations": len(self.relations),
            "causal": causal_count,
            "correlation": correl_count,
            "avg_weight": (
                sum(r.weight for r in self.relations.values()) / max(len(self.relations), 1)
            ),
            "avg_confidence": (
                sum(r.confidence for r in self.relations.values()) / max(len(self.relations), 1)
            ),
        }

    def to_dict(self) -> dict:
        return {
            rid: r.to_dict()
            for rid, r in self.relations.items()
        }

    @classmethod
    def from_dict(cls, data: dict) -> CausalModel:
        model = cls()
        for rid, rdata in data.items():
            model.relations[rid] = CausalRelation.from_dict(rdata)
        return model
