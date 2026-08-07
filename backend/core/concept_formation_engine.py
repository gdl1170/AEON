from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.abstraction_engine import AbstractionEngine
from core.pattern_detection import PatternDetectionEngine


@dataclass
class FormedConcept:
    id: str
    label: str
    embedding: np.ndarray
    properties: Dict[str, Any]
    relations: List[Dict[str, Any]]
    origin_events: List[Dict[str, Any]]
    confidence: float
    stability: float
    age: float
    language_labels: Dict[str, str]
    historical_versions: List[Dict[str, Any]]
    formed_at: float
    last_updated: float
    experience_count: int = 1
    category_id: Optional[str] = None
    parent_concept_id: Optional[str] = None
    is_emergent: bool = False
    linguistic_name: str = ""
    decay_rate: float = 0.01

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label[:40],
            "confidence": round(self.confidence, 3),
            "stability": round(self.stability, 3),
            "age": round(time.time() - self.formed_at, 1),
            "experience_count": self.experience_count,
            "is_emergent": self.is_emergent,
            "linguistic_name": self.linguistic_name or self.label[:40],
            "language_labels": self.language_labels,
            "category_id": self.category_id,
            "parent_concept_id": self.parent_concept_id,
            "properties": {k: str(v)[:40] for k, v in self.properties.items()},
            "relations": self.relations[-5:],
            "origin_events": self.origin_events[-3:],
            "historical_versions_count": len(self.historical_versions),
        }


class ConceptFormationEngine:
    def __init__(self, embed_fn: Callable = lambda x: np.zeros(64),
                 similarity_threshold: float = 0.6) -> None:
        self.concepts: Dict[str, FormedConcept] = {}
        self.pattern_detector = PatternDetectionEngine(
            similarity_threshold=similarity_threshold,
        )
        self.abstraction_engine = AbstractionEngine()
        self.embed_fn = embed_fn
        self._total_formations: int = 0
        self._total_emergent: int = 0
        self._contradictions_resolved: int = 0
        self._concept_history: List[Dict] = []

    def observe_experience(self, embedding: np.ndarray,
                           features: Optional[List[str]] = None,
                           source_id: str = "",
                           context: str = "",
                           metadata: Optional[Dict] = None) -> Optional[str]:
        features = features or []
        pattern = self.pattern_detector.analyze_event(
            embedding, features, source_id, context,
        )
        if not pattern:
            return None

        if pattern.frequency >= self.pattern_detector.min_occurrences:
            existing = self._find_by_embedding(pattern.avg_embedding)
            if existing:
                self._reinforce_concept(existing, embedding, features, metadata)
                return existing.id

            return self._form_concept_from_pattern(
                pattern, features, context, metadata,
            )
        return None

    def _form_concept_from_pattern(self, pattern, features, context, metadata) -> str:
        cid = str(uuid.uuid4())[:8]
        label = self._generate_label(pattern, features)
        concept = FormedConcept(
            id=cid,
            label=label,
            embedding=pattern.avg_embedding.copy(),
            properties={
                "features": features[:],
                "context": context,
                "frequency": pattern.frequency,
                "source": metadata.get("source", "pattern") if metadata else "pattern",
            },
            relations=[],
            origin_events=[{
                "type": "pattern_detection",
                "time": time.time(),
                "pattern_id": pattern.id,
                "context": context,
            }],
            confidence=min(0.9, pattern.stability * 0.8),
            stability=pattern.stability,
            age=0.0,
            language_labels={},
            historical_versions=[],
            formed_at=time.time(),
            last_updated=time.time(),
            is_emergent=pattern.frequency < 3,
        )
        self.concepts[cid] = concept
        self._total_formations += 1
        if concept.is_emergent:
            self._total_emergent += 1
        self._concept_history.append({
            "event": "formation",
            "concept_id": cid,
            "label": label,
            "time": time.time(),
        })
        return cid

    def _find_by_embedding(self, embedding: np.ndarray,
                           threshold: float = 0.7) -> Optional[FormedConcept]:
        best = None
        best_sim = threshold
        for c in self.concepts.values():
            sim = float(np.dot(embedding, c.embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(c.embedding) + 1e-8
            ))
            if sim > best_sim:
                best_sim = sim
                best = c
        return best

    def _reinforce_concept(self, concept: FormedConcept,
                           embedding: np.ndarray,
                           features: List[str],
                           metadata: Optional[Dict] = None) -> None:
        concept.experience_count += 1
        n = concept.experience_count
        concept.embedding = (concept.embedding * (n - 1) + embedding) / n
        norm = np.linalg.norm(concept.embedding)
        if norm > 0:
            concept.embedding = concept.embedding / norm
        concept.confidence = min(1.0, concept.confidence + 0.05)
        concept.stability = concept.experience_count / (concept.experience_count + 1)
        concept.last_updated = time.time()
        for f in features:
            if f not in concept.properties.get("features", []):
                concept.properties.setdefault("features", []).append(f)

    def _generate_label(self, pattern, features: List[str]) -> str:
        if features:
            return "_".join(features[:3])
        return f"concept_{uuid.uuid4().hex[:6]}"

    def form_category(self, concept_ids: List[str],
                      category_label: str = "") -> Optional[str]:
        valid = [cid for cid in concept_ids if cid in self.concepts]
        if len(valid) < 2:
            return None

        embeddings = [self.concepts[cid].embedding for cid in valid]
        features = [
            list(self.concepts[cid].properties.get("features", []))
            for cid in valid
        ]
        abstraction = self.abstraction_engine.abstract(
            member_ids=valid,
            member_embeddings=embeddings,
            member_features=features,
            label=category_label,
        )

        cat_id = str(uuid.uuid4())[:8]
        cat_concept = FormedConcept(
            id=cat_id,
            label=abstraction.label,
            embedding=abstraction.embedding,
            properties={
                "features": abstraction.common_features,
                "type": "category",
                "member_count": len(valid),
                "depth": abstraction.depth,
            },
            relations=[{"target": vid, "type": "member_of", "strength": 0.7}
                       for vid in valid],
            origin_events=[{
                "type": "categorization",
                "time": time.time(),
                "members": valid[:],
                "label": abstraction.label,
            }],
            confidence=abstraction.confidence,
            stability=min(1.0, len(valid) * 0.2),
            age=0.0,
            language_labels={},
            historical_versions=[],
            formed_at=time.time(),
            last_updated=time.time(),
            category_id=cat_id,
        )
        self.concepts[cat_id] = cat_concept
        for vid in valid:
            self.concepts[vid].category_id = cat_id

        self._total_formations += 1
        self._concept_history.append({
            "event": "categorization",
            "concept_id": cat_id,
            "label": abstraction.label,
            "members": valid,
            "time": time.time(),
        })
        return cat_id

    def generate_by_induction(self, premise_concepts: List[str],
                              embed_fn: Callable,
                              label: str = "") -> Optional[str]:
        valid = [cid for cid in premise_concepts if cid in self.concepts]
        if len(valid) < 2:
            return None

        avg_emb = np.mean([self.concepts[cid].embedding for cid in valid], axis=0)
        norm = np.linalg.norm(avg_emb)
        if norm > 0:
            avg_emb = avg_emb / norm

        common_features = []
        for cid in valid:
            cf = self.concepts[cid].properties.get("features", [])
            common_features.append(set(cf))
        if common_features:
            shared = common_features[0]
            for s in common_features[1:]:
                shared = shared & s
        else:
            shared = set()

        label = label or f"general_{uuid.uuid4().hex[:6]}"
        cid = str(uuid.uuid4())[:8]
        concept = FormedConcept(
            id=cid,
            label=label,
            embedding=avg_emb,
            properties={
                "features": list(shared),
                "type": "induced",
                "source_concepts": valid,
            },
            relations=[{"target": v, "type": "generalization_of", "strength": 0.6}
                       for v in valid],
            origin_events=[{
                "type": "induction",
                "time": time.time(),
                "premises": valid,
            }],
            confidence=0.5,
            stability=0.5,
            age=0.0,
            language_labels={},
            historical_versions=[],
            formed_at=time.time(),
            last_updated=time.time(),
        )
        self.concepts[cid] = concept
        self._total_formations += 1
        return cid

    def generate_by_analogy(self, source_id: str, target_id: str,
                            embed_fn: Callable,
                            label: str = "") -> Optional[str]:
        if source_id not in self.concepts or target_id not in self.concepts:
            return None
        s = self.concepts[source_id]
        t = self.concepts[target_id]
        blended = (s.embedding + t.embedding) / 2
        norm = np.linalg.norm(blended)
        if norm > 0:
            blended = blended / norm

        combined_features = list(set(
            s.properties.get("features", []) + t.properties.get("features", [])
        ))

        label = label or f"{s.label}_{t.label}"
        cid = str(uuid.uuid4())[:8]
        concept = FormedConcept(
            id=cid,
            label=label,
            embedding=blended,
            properties={
                "features": combined_features,
                "type": "analogy",
                "source": source_id,
                "target": target_id,
            },
            relations=[
                {"target": source_id, "type": "analogous_to", "strength": 0.5},
                {"target": target_id, "type": "analogous_to", "strength": 0.5},
            ],
            origin_events=[{
                "type": "analogy",
                "time": time.time(),
                "source": source_id,
                "target": target_id,
            }],
            confidence=0.4,
            stability=0.4,
            age=0.0,
            language_labels={},
            historical_versions=[],
            formed_at=time.time(),
            last_updated=time.time(),
        )
        self.concepts[cid] = concept
        self._total_formations += 1
        return cid

    def generate_by_combination(self, concept_a: str, concept_b: str,
                                 embed_fn: Callable,
                                 label: str = "") -> Optional[str]:
        return self.generate_by_analogy(concept_a, concept_b, embed_fn, label)

    def assign_language_label(self, concept_id: str,
                              name: str,
                              description: str = "",
                              grammatical_category: str = "noun") -> bool:
        concept = self.concepts.get(concept_id)
        if not concept:
            return False
        concept.linguistic_name = name
        concept.language_labels = {
            "name": name,
            "description": description,
            "grammatical_category": grammatical_category,
            "assigned_at": time.time(),
        }
        concept.properties["linguistic_name"] = name
        self._concept_history.append({
            "event": "language_label_assigned",
            "concept_id": concept_id,
            "label": name,
            "time": time.time(),
        })
        return True

    def detect_contradiction(self, concept_id: str,
                              new_evidence_embedding: np.ndarray,
                              threshold: float = 0.3) -> Tuple[bool, float]:
        concept = self.concepts.get(concept_id)
        if not concept:
            return False, 0.0
        sim = float(np.dot(concept.embedding, new_evidence_embedding) / (
            np.linalg.norm(concept.embedding) * np.linalg.norm(new_evidence_embedding) + 1e-8
        ))
        contradiction = sim < threshold
        if contradiction:
            concept.historical_versions.append({
                "version": len(concept.historical_versions) + 1,
                "time": time.time(),
                "reason": "contradiction_detected",
                "previous_embedding": concept.embedding.tolist(),
            })
            self._contradictions_resolved += 1
        return contradiction, sim

    def evolve_concepts(self, current_time: float) -> int:
        evolved = 0
        for c in self.concepts.values():
            age = current_time - c.last_updated
            if age > 3600 and c.stability > 0.8:
                c.confidence = min(1.0, c.confidence + 0.01)
            if age > 86400 and c.experience_count < 2:
                c.confidence = max(0.1, c.confidence - c.decay_rate)
                c.stability = max(0.1, c.stability - c.decay_rate * 0.5)
            if c.confidence < 0.15:
                c.historical_versions.append({
                    "version": len(c.historical_versions) + 1,
                    "time": current_time,
                    "reason": "decay",
                })
                evolved += 1
        return evolved

    def get_emergent_concepts(self) -> List[FormedConcept]:
        return [c for c in self.concepts.values() if c.is_emergent]

    def get_active_concepts(self, min_confidence: float = 0.3) -> List[FormedConcept]:
        return [c for c in self.concepts.values() if c.confidence >= min_confidence]

    def get_decayed_concepts(self, threshold: float = 0.2) -> List[FormedConcept]:
        return [c for c in self.concepts.values() if c.confidence < threshold]

    def get_concept_graph(self) -> Dict:
        nodes = []
        for cid, c in self.concepts.items():
            nodes.append({
                "id": cid,
                "label": c.linguistic_name or c.label,
                "confidence": round(c.confidence, 3),
                "stability": round(c.stability, 3),
                "is_emergent": c.is_emergent,
                "experience_count": c.experience_count,
            })
        links = []
        for c in self.concepts.values():
            for r in c.relations:
                links.append({
                    "source": c.id,
                    "target": r.get("target", ""),
                    "type": r.get("type", "related"),
                    "strength": r.get("strength", 0.5),
                })
        return {"nodes": nodes, "links": links}

    def get_state(self) -> Dict:
        return {
            "total_concepts": len(self.concepts),
            "total_formations": self._total_formations,
            "emergent_concepts": self._total_emergent,
            "contradictions_resolved": self._contradictions_resolved,
            "active_concepts": len(self.get_active_concepts()),
            "decayed_concepts": len(self.get_decayed_concepts()),
            "categories": len([c for c in self.concepts.values()
                               if c.properties.get("type") == "category"]),
            "abstractions": self.abstraction_engine.get_state(),
            "patterns": self.pattern_detector.get_state(),
            "recent_history": self._concept_history[-10:],
        }
