from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import numpy as np


@dataclass
class ConceptNode:
    id: str
    label: str
    vector: np.ndarray
    abstraction_level: float = 0.5
    confidence: float = 0.5
    reliability: float = 0.5
    experiences: List[str] = field(default_factory=list)
    relations: Dict[str, List[str]] = field(default_factory=dict)
    evolution_history: List[Dict[str, Any]] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    usage_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "abstraction_level": round(self.abstraction_level, 3),
            "confidence": round(self.confidence, 3),
            "reliability": round(self.reliability, 3),
            "experience_count": len(self.experiences),
            "relation_count": sum(len(v) for v in self.relations.values()),
            "usage_count": self.usage_count,
        }


class ConceptSpaceEngine:
    def __init__(self, embed_fn: Optional[Callable] = None) -> None:
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.concepts: Dict[str, ConceptNode] = {}
        self.total_created = 0
        self.total_merged = 0
        self.total_decayed = 0

    def create_concept(self, label: str, vector: np.ndarray,
                        abstraction: float = 0.5) -> str:
        cid = f"cpt_{int(time.time() * 1000)}_{len(self.concepts)}"
        node = ConceptNode(
            id=cid,
            label=label,
            vector=vector,
            abstraction_level=abstraction,
        )
        self.concepts[cid] = node
        self.total_created += 1
        return cid

    def add_relation(self, source_id: str, target_id: str,
                      relation_type: str = "associated") -> bool:
        source = self.concepts.get(source_id)
        target = self.concepts.get(target_id)
        if source is None or target is None:
            return False
        if relation_type not in source.relations:
            source.relations[relation_type] = []
        if target_id not in source.relations[relation_type]:
            source.relations[relation_type].append(target_id)
        if relation_type not in target.relations:
            target.relations[relation_type] = []
        if source_id not in target.relations[relation_type]:
            target.relations[relation_type].append(source_id)
        return True

    def search(self, query_vector: np.ndarray, top_k: int = 10) -> List[Dict[str, Any]]:
        scored = []
        for cid, node in self.concepts.items():
            if node.vector is None:
                continue
            sim = float(np.dot(query_vector, node.vector) /
                       (np.linalg.norm(query_vector) * np.linalg.norm(node.vector) + 1e-8))
            scored.append((sim, cid, node))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "id": cid,
                "label": node.label,
                "similarity": round(sim, 4),
                "abstraction": round(node.abstraction_level, 3),
                "confidence": round(node.confidence, 3),
            }
            for sim, cid, node in scored[:top_k]
        ]

    def reinforce(self, concept_id: str, delta: float = 0.05) -> None:
        node = self.concepts.get(concept_id)
        if node is None:
            return
        node.confidence = min(1.0, node.confidence + delta)
        node.reliability = min(1.0, node.reliability + delta * 0.5)
        node.usage_count += 1
        node.last_updated = time.time()

    def decay(self, rate: float = 0.01, threshold: float = 0.1) -> int:
        decayed = 0
        now = time.time()
        for cid, node in list(self.concepts.items()):
            age_hours = (now - node.last_updated) / 3600
            if age_hours > 24:
                node.confidence = max(0.0, node.confidence - rate * age_hours * 0.1)
                node.reliability = max(0.0, node.reliability - rate * age_hours * 0.05)
            if node.confidence < threshold and node.reliability < threshold and node.usage_count < 3:
                del self.concepts[cid]
                decayed += 1
        if decayed > 0:
            self.total_decayed += decayed
        return decayed

    def merge_similar(self, threshold: float = 0.9) -> int:
        cids = list(self.concepts.keys())
        merged = 0
        for i in range(len(cids)):
            if cids[i] not in self.concepts:
                continue
            for j in range(i + 1, len(cids)):
                if cids[j] not in self.concepts:
                    continue
                a = self.concepts[cids[i]]
                b = self.concepts[cids[j]]
                if a.vector is None or b.vector is None:
                    continue
                sim = float(np.dot(a.vector, b.vector) /
                          (np.linalg.norm(a.vector) * np.linalg.norm(b.vector) + 1e-8))
                if sim >= threshold:
                    a.vector = (a.vector + b.vector) / 2
                    a.abstraction_level = (a.abstraction_level + b.abstraction_level) / 2
                    a.confidence = max(a.confidence, b.confidence)
                    a.reliability = (a.reliability + b.reliability) / 2
                    a.experiences.extend(b.experiences)
                    a.usage_count += b.usage_count
                    for rtype, targets in b.relations.items():
                        for t in targets:
                            if t in self.concepts and t != a.id:
                                self.add_relation(a.id, t, rtype)
                    del self.concepts[cids[j]]
                    merged += 1
        if merged > 0:
            self.total_merged += merged
        return merged

    def get_graph(self) -> Dict[str, Any]:
        nodes = [c.to_dict() for c in self.concepts.values()]
        edges = []
        for cid, node in self.concepts.items():
            for rtype, targets in node.relations.items():
                for t in targets:
                    if t in self.concepts:
                        edges.append({"source": cid, "target": t, "type": rtype})
        return {"nodes": nodes, "edges": edges}

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_concepts": len(self.concepts),
            "total_created": self.total_created,
            "total_merged": self.total_merged,
            "total_decayed": self.total_decayed,
            "active_concepts": sum(1 for c in self.concepts.values() if c.confidence > 0.3),
            "avg_abstraction": (
                round(sum(c.abstraction_level for c in self.concepts.values()) / max(len(self.concepts), 1), 3)
            ),
            "avg_confidence": (
                round(sum(c.confidence for c in self.concepts.values()) / max(len(self.concepts), 1), 3)
            ),
        }

    def reset(self) -> None:
        self.concepts.clear()
        self.total_created = 0
        self.total_merged = 0
        self.total_decayed = 0
