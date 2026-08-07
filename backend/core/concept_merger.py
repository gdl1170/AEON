from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from core.concept_formation_engine import FormedConcept

log = logging.getLogger("aeon.concept_merger")


class ConceptMerger:
    def __init__(
        self,
        embed_fn: callable = lambda x: np.zeros(64),
        label_weight: float = 0.35,
        embedding_weight: float = 0.30,
        relation_weight: float = 0.20,
        property_weight: float = 0.15,
        merge_threshold: float = 0.55,
    ):
        self.embed_fn = embed_fn
        self.label_weight = label_weight
        self.embedding_weight = embedding_weight
        self.relation_weight = relation_weight
        self.property_weight = property_weight
        self.merge_threshold = merge_threshold

    def _label_similarity(self, a: str, b: str) -> float:
        a_lower = a.lower().strip()
        b_lower = b.lower().strip()
        if a_lower == b_lower:
            return 1.0
        if a_lower in b_lower or b_lower in a_lower:
            return 0.8
        from difflib import SequenceMatcher
        return SequenceMatcher(None, a_lower, b_lower).ratio()

    def _embedding_similarity(self, emb_a: np.ndarray, emb_b: np.ndarray) -> float:
        if emb_a.size == 0 or emb_b.size == 0:
            return 0.0
        norm_a = np.linalg.norm(emb_a)
        norm_b = np.linalg.norm(emb_b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(emb_a, emb_b) / (norm_a * norm_b))

    def _relation_overlap(
        self, rels_a: List[Dict[str, Any]], rels_b: List[Dict[str, Any]]
    ) -> float:
        if not rels_a or not rels_b:
            return 0.0
        set_a: Set[Tuple[str, str, str]] = set()
        for r in rels_a:
            subj = r.get("target", r.get("subject", "")).lower()
            pred = r.get("type", r.get("predicate", "")).lower()
            obj = r.get("value", r.get("object", "")).lower()
            set_a.add((subj, pred, obj))
        set_b: Set[Tuple[str, str, str]] = set()
        for r in rels_b:
            subj = r.get("target", r.get("subject", "")).lower()
            pred = r.get("type", r.get("predicate", "")).lower()
            obj = r.get("value", r.get("object", "")).lower()
            set_b.add((subj, pred, obj))
        intersection = set_a & set_b
        union = set_a | set_b
        return len(intersection) / len(union) if union else 0.0

    def _property_overlap(
        self, props_a: Dict[str, Any], props_b: Dict[str, Any]
    ) -> float:
        if not props_a or not props_b:
            return 0.0
        keys_a = set(str(k).lower() for k in props_a)
        keys_b = set(str(k).lower() for k in props_b)
        intersection = keys_a & keys_b
        union = keys_a | keys_b
        return len(intersection) / len(union) if union else 0.0

    def similarity(
        self,
        label_a: str,
        label_b: str,
        emb_a: np.ndarray = np.zeros(64),
        emb_b: np.ndarray = np.zeros(64),
        rels_a: Optional[List[Dict[str, Any]]] = None,
        rels_b: Optional[List[Dict[str, Any]]] = None,
        props_a: Optional[Dict[str, Any]] = None,
        props_b: Optional[Dict[str, Any]] = None,
    ) -> float:
        label_sim = self._label_similarity(label_a, label_b)
        emb_sim = self._embedding_similarity(emb_a, emb_b)
        rel_sim = self._relation_overlap(rels_a or [], rels_b or [])
        prop_sim = self._property_overlap(props_a or {}, props_b or {})

        score = (
            self.label_weight * label_sim
            + self.embedding_weight * emb_sim
            + self.relation_weight * rel_sim
            + self.property_weight * prop_sim
        )
        return score

    def merge(
        self,
        target: FormedConcept,
        source: FormedConcept,
    ) -> FormedConcept:
        if target is source or target.id == source.id:
            return target
        target.experience_count += source.experience_count
        target.confidence = min(
            0.95, target.confidence + (1 - target.confidence) * source.confidence * 0.3
        )
        for k, v in source.properties.items():
            if k not in target.properties:
                target.properties[k] = v
        existing_rel_keys: Set[str] = set()
        for r in target.relations:
            key = f"{r.get('subject','')}|{r.get('type','')}|{r.get('object','')}"
            existing_rel_keys.add(key)
        for r in source.relations:
            key = f"{r.get('subject','')}|{r.get('type','')}|{r.get('object','')}"
            if key not in existing_rel_keys:
                target.relations.append(r)
                existing_rel_keys.add(key)
        for ev in source.origin_events:
            target.origin_events.append(ev)
        for lang, label in source.language_labels.items():
            if lang not in target.language_labels:
                target.language_labels[lang] = label
        target.stability = min(1.0, target.stability + source.stability * 0.15)
        target.last_updated = __import__("time").time()
        return target

    def merge_candidates(
        self, concepts: List[FormedConcept]
    ) -> List[FormedConcept]:
        if len(concepts) <= 1:
            return concepts

        merged: List[FormedConcept] = []
        used: Set[str] = set()

        for i, a in enumerate(concepts):
            if a.id in used:
                continue
            best = a
            for j, b in enumerate(concepts):
                if i == j or b.id in used:
                    continue
                if b.id == a.id:
                    continue
                sim = self.similarity(
                    a.label, b.label,
                    a.embedding, b.embedding,
                    a.relations, b.relations,
                    a.properties, b.properties,
                )
                if sim >= self.merge_threshold:
                    best = self.merge(best, b)
                    used.add(b.id)
                    log.info("Merged '%s' <- '%s' (sim=%.3f)", a.label, b.label, sim)
            merged.append(best)
            used.add(a.id)

        return merged
