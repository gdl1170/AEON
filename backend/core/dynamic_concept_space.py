from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np


@dataclass
class DynamicConcept:
    id: str
    label: str
    vector: np.ndarray
    abstraction_level: float
    confidence: float
    stability: float
    age: float
    usage_count: int
    semantic_drift: List[Tuple[float, np.ndarray]]
    relations: List[Dict[str, Any]]
    experience_ids: List[str]
    language_links: Dict[str, str]
    created_at: float
    last_used: float
    is_active: bool = True


@dataclass
class DynamicRelation:
    source_id: str
    target_id: str
    relation_type: str
    weight: float
    created_at: float
    last_reinforced: float
    evidence_count: int = 1


class DynamicConceptSpace:
    def __init__(self, embed_fn: Callable):
        self.embed_fn = embed_fn
        self.concepts: Dict[str, DynamicConcept] = {}
        self.relations: List[DynamicRelation] = []
        self.evolution_history: List[Dict[str, Any]] = []

        self.total_concepts_created: int = 0
        self.total_concepts_merged: int = 0
        self.total_relations_formed: int = 0

    def create_concept(self, label: str, vector: np.ndarray,
                       source_experience: str = "",
                       language: str = "it") -> str:
        existing = self._find_by_label(label)
        if existing:
            return self._reinforce_concept(existing, vector)

        cid = str(uuid.uuid4())[:8]
        self.concepts[cid] = DynamicConcept(
            id=cid,
            label=label,
            vector=vector.copy(),
            abstraction_level=0.0,
            confidence=0.4,
            stability=0.3,
            age=0.0,
            usage_count=1,
            semantic_drift=[(time.time(), vector.copy())],
            relations=[],
            experience_ids=[source_experience] if source_experience else [],
            language_links={language: label},
            created_at=time.time(),
            last_used=time.time(),
        )
        self.total_concepts_created += 1
        self._record_evolution("concept_created", cid, label)
        return cid

    def _find_by_label(self, label: str) -> Optional[str]:
        for cid, c in self.concepts.items():
            if c.label.lower() == label.lower():
                return cid
            if label.lower() in [v.lower() for v in c.language_links.values()]:
                return cid
        return None

    def _reinforce_concept(self, cid: str, vector: np.ndarray) -> str:
        c = self.concepts.get(cid)
        if c is None:
            return cid
        lr = 0.1
        c.vector = c.vector * (1 - lr) + vector * lr
        c.vector = c.vector / (np.linalg.norm(c.vector) + 1e-8)
        c.confidence = min(1.0, c.confidence + 0.05)
        c.stability = min(1.0, c.stability + 0.03)
        c.usage_count += 1
        c.last_used = time.time()
        drift = float(np.linalg.norm(c.vector - vector))
        if drift > 0.05:
            c.semantic_drift.append((time.time(), c.vector.copy()))
            if len(c.semantic_drift) > 50:
                c.semantic_drift = c.semantic_drift[-30:]
        return cid

    def relate(self, source_id: str, target_id: str,
               relation_type: str = "related",
               weight: float = 0.5) -> bool:
        if source_id not in self.concepts or target_id not in self.concepts:
            return False

        for r in self.relations:
            if r.source_id == source_id and r.target_id == target_id:
                r.weight = min(1.0, r.weight + 0.1)
                r.last_reinforced = time.time()
                r.evidence_count += 1
                return True

        self.relations.append(DynamicRelation(
            source_id=source_id,
            target_id=target_id,
            relation_type=relation_type,
            weight=weight,
            created_at=time.time(),
            last_reinforced=time.time(),
        ))
        self.total_relations_formed += 1
        self._record_evolution("relation_formed", source_id,
                               f"{relation_type} -> {target_id[:6]}")
        return True

    def search(self, vector: np.ndarray, top_k: int = 5) -> List[Tuple[DynamicConcept, float]]:
        scored = []
        for c in self.concepts.values():
            sim = self._cosine_sim(vector, c.vector)
            score = sim * c.confidence * (0.5 + 0.5 * c.stability)
            scored.append((c, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    def evolve_concepts(self, decay_threshold: float = 0.15) -> int:
        decayed = 0
        now = time.time()
        for cid, c in list(self.concepts.items()):
            c.age = now - c.created_at
            elapsed = now - c.last_used
            if elapsed > 3600 and c.usage_count < 3:
                c.stability = max(0.0, c.stability - 0.02)
                c.confidence = max(0.0, c.confidence - 0.01)
                if c.stability < decay_threshold and c.age > 3600:
                    c.is_active = False
                    decayed += 1
            elif elapsed < 600:
                c.confidence = min(1.0, c.confidence + 0.005)

        self._record_evolution("concept_decay", "", f"{decayed} concepts decayed")
        return decayed

    def merge_similar(self, threshold: float = 0.85) -> int:
        merged = 0
        ids = list(self.concepts.keys())
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                c1 = self.concepts.get(ids[i])
                c2 = self.concepts.get(ids[j])
                if c1 is None or c2 is None or not c1.is_active or not c2.is_active:
                    continue
                sim = self._cosine_sim(c1.vector, c2.vector)
                if sim > threshold:
                    if c1.usage_count >= c2.usage_count:
                        self._merge_into(c1, c2)
                        merged += 1
                    else:
                        self._merge_into(c2, c1)
                        merged += 1
        return merged

    def _merge_into(self, target: DynamicConcept, source: DynamicConcept) -> None:
        w_total = target.usage_count + source.usage_count
        target.vector = (target.vector * target.usage_count
                         + source.vector * source.usage_count) / w_total
        target.confidence = max(target.confidence, source.confidence)
        target.stability = min(1.0, (target.stability + source.stability) / 2 + 0.1)
        target.usage_count = w_total
        target.experience_ids.extend(source.experience_ids)
        if len(target.experience_ids) > 200:
            target.experience_ids = target.experience_ids[-100:]
        for lang, word in source.language_links.items():
            if lang not in target.language_links:
                target.language_links[lang] = word
        for r in self.relations:
            if r.source_id == source.id:
                r.source_id = target.id
            if r.target_id == source.id:
                r.target_id = target.id
        del self.concepts[source.id]
        self.total_concepts_merged += 1
        self._record_evolution("concepts_merged", target.id,
                               f"merged {source.label} into {target.label}")

    def get_concept_graph(self) -> Dict[str, Any]:
        nodes = []
        for c in self.concepts.values():
            if c.is_active:
                nodes.append({
                    "id": c.id,
                    "label": c.label,
                    "abstraction": round(c.abstraction_level, 2),
                    "confidence": round(c.confidence, 3),
                    "stability": round(c.stability, 3),
                    "usage": c.usage_count,
                    "languages": list(c.language_links.keys()),
                })
        links = [
            {
                "source": r.source_id,
                "target": r.target_id,
                "type": r.relation_type,
                "weight": round(r.weight, 2),
            }
            for r in self.relations if r.weight > 0.1
        ]
        return {"nodes": nodes, "links": links, "active_count": len(nodes)}

    def get_state(self) -> Dict[str, Any]:
        active = [c for c in self.concepts.values() if c.is_active]
        return {
            "total_concepts": len(self.concepts),
            "active_concepts": len(active),
            "total_relations": len(self.relations),
            "abstraction_avg": float(np.mean([c.abstraction_level for c in active]))
            if active else 0.0,
            "confidence_avg": float(np.mean([c.confidence for c in active]))
            if active else 0.0,
            "stability_avg": float(np.mean([c.stability for c in active]))
            if active else 0.0,
            "usages_avg": float(np.mean([c.usage_count for c in active]))
            if active else 0.0,
            "total_created": self.total_concepts_created,
            "total_merged": self.total_concepts_merged,
            "total_relations_formed": self.total_relations_formed,
            "evolution_events": len(self.evolution_history),
        }

    def _record_evolution(self, event: str, concept_id: str, detail: str) -> None:
        self.evolution_history.append({
            "time": time.time(),
            "event": event,
            "concept_id": concept_id,
            "detail": detail,
        })
        if len(self.evolution_history) > 200:
            self.evolution_history = self.evolution_history[-100:]

    @staticmethod
    def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))
