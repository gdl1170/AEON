from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class ConceptNode:
    id: str
    label: str
    embedding: np.ndarray
    meaning: str = ""
    context: str = ""
    related_concepts: List[str] = field(default_factory=list)
    confidence: float = 0.5
    experience_count: int = 0
    source: str = "experience"
    historical_trace: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label[:40],
            "meaning": self.meaning[:80] if self.meaning else "",
            "context": self.context[:80] if self.context else "",
            "related_concepts": self.related_concepts[:8],
            "confidence": round(self.confidence, 3),
            "experience_count": self.experience_count,
            "historical_trace": self.historical_trace[-5:],
            "age": round(time.time() - self.created_at, 1),
        }


@dataclass
class Relation:
    source_id: str
    target_id: str
    relation_type: str
    weight: float
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "source": self.source_id[:8],
            "target": self.target_id[:8],
            "type": self.relation_type,
            "weight": round(self.weight, 3),
        }


class SemanticGraph:
    def __init__(self) -> None:
        self.concepts: Dict[str, ConceptNode] = {}
        self.relations: List[Relation] = []

    def add_concept(self, label: str, embedding: np.ndarray,
                    source: str = "experience",
                    confidence: float = 0.5,
                    context: str = "",
                    meaning: str = "") -> str:
        for c in list(self.concepts.values()):          # another thread may be adding one
            if c.label.lower() == label.lower():
                c.experience_count += 1
                c.confidence = min(1.0, c.confidence + 0.05)
                c.last_updated = time.time()
                if context and context != c.context:
                    c.historical_trace.append(f"context:{context[:40]}")
                if len(c.historical_trace) > 20:
                    c.historical_trace = c.historical_trace[-20:]
                return c.id
        cid = str(uuid.uuid4())[:8]
        concept = ConceptNode(
            id=cid, label=label, embedding=embedding,
            meaning=meaning, context=context,
            confidence=confidence, source=source,
        )
        if source:
            concept.historical_trace.append(f"created_from:{source}")
        self.concepts[cid] = concept
        return cid

    def relate(self, source_id: str, target_id: str,
               relation_type: str = "related",
               weight: float = 0.5) -> None:
        if source_id not in self.concepts or target_id not in self.concepts:
            return
        rel = Relation(
            source_id=source_id, target_id=target_id,
            relation_type=relation_type, weight=weight,
        )
        self.relations.append(rel)
        if target_id not in self.concepts[source_id].related_concepts:
            self.concepts[source_id].related_concepts.append(target_id)
        if source_id not in self.concepts[target_id].related_concepts:
            self.concepts[target_id].related_concepts.append(source_id)
        if len(self.relations) > 5000:
            self.relations = self.relations[-3000:]

    def find_concept(self, label: str) -> Optional[ConceptNode]:
        for c in list(self.concepts.values()):          # another thread may be adding one
            if c.label.lower() == label.lower():
                return c
        return None

    def search(self, embedding: np.ndarray, top_k: int = 5) -> List[ConceptNode]:
        scored = []
        for c in list(self.concepts.values()):          # another thread may be adding one
            sim = float(np.dot(embedding, c.embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(c.embedding) + 1e-8
            ))
            scored.append((sim * c.confidence, c))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [c for _, c in scored[:top_k]]

    def get_connections_to_neurons(self, neurons: Dict,
                                    threshold: float = 0.3) -> List[Tuple[str, str, float]]:
        links = []
        for cid, concept in list(self.concepts.items()):
            for nid, n in neurons.items():
                sim = float(np.dot(concept.embedding, n.internal_state) / (
                    np.linalg.norm(concept.embedding) * np.linalg.norm(n.internal_state) + 1e-8
                ))
                if sim > threshold:
                    links.append((cid, nid, sim))
        return links

    def get_evolution(self) -> Dict:
        return {
            "total_concepts": len(self.concepts),
            "total_relations": len(self.relations),
            "avg_confidence": round(
                float(np.mean([c.confidence for c in self.concepts.values()])), 3
            ) if self.concepts else 0,
            "recent_concepts": [
                c.to_dict() for c in sorted(
                    self.concepts.values(), key=lambda x: x.created_at, reverse=True,
                )[:10]
            ],
        }

    def get_state(self) -> Dict:
        return self.get_evolution()
