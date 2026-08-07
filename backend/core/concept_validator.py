from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.concept_formation_engine import FormedConcept

log = logging.getLogger("aeon.concept_validator")


class ConceptValidationResult:
    def __init__(
        self,
        concept_id: str,
        label: str,
        source_independence: float = 0.5,
        neural_consensus: float = 0.5,
        temporal_stability: float = 0.5,
        overall_confidence: float = 0.5,
        flags: Optional[List[str]] = None,
    ):
        self.concept_id = concept_id
        self.label = label
        self.source_independence = source_independence
        self.neural_consensus = neural_consensus
        self.temporal_stability = temporal_stability
        self.overall_confidence = overall_confidence
        self.flags = flags or []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept_id": self.concept_id,
            "label": self.label,
            "source_independence": round(self.source_independence, 3),
            "neural_consensus": round(self.neural_consensus, 3),
            "temporal_stability": round(self.temporal_stability, 3),
            "overall_confidence": round(self.overall_confidence, 3),
            "flags": self.flags,
        }


class ConceptValidator:
    def __init__(
        self,
        source_weight: float = 0.35,
        consensus_weight: float = 0.35,
        temporal_weight: float = 0.30,
    ):
        self.source_weight = source_weight
        self.consensus_weight = consensus_weight
        self.temporal_weight = temporal_weight

    def _compute_source_independence(
        self, concept: FormedConcept
    ) -> float:
        sources: set = set()
        for ev in concept.origin_events:
            src = ev.get("source", ev.get("source_id", ""))
            if src:
                sources.add(str(src))
        for r in concept.relations:
            src = r.get("source", "")
            if src:
                sources.add(str(src))
        if not sources:
            return 0.15
        n_sources = len(sources)
        if n_sources == 1:
            return 0.4
        if n_sources == 2:
            return 0.6
        return min(0.95, 0.5 + n_sources * 0.08)

    def _compute_neural_consensus(
        self, concept: FormedConcept,
        all_concepts: Optional[Dict[str, FormedConcept]] = None,
    ) -> float:
        n_relations = len(concept.relations)
        if n_relations == 0:
            return 0.2

        connected_ids: set = set()
        for r in concept.relations:
            t = r.get("target", r.get("object", ""))
            if t:
                connected_ids.add(str(t))
        n_connections = len(connected_ids)

        base = 0.3 + min(0.5, n_relations * 0.05)
        if n_connections > 1:
            base += 0.1

        if all_concepts and len(all_concepts) > 0:
            network_ratio = n_connections / max(len(all_concepts), 1)
            base += min(0.2, network_ratio * 0.5)

        return min(0.95, base)

    def _compute_temporal_stability(self, concept: FormedConcept) -> float:
        now = time.time()
        age = now - concept.formed_at
        if age < 60:
            return 0.2
        if age < 300:
            return 0.3 + age / 300 * 0.2
        if age < 3600:
            return 0.5 + min(age / 3600, 1.0) * 0.2
        if age < 86400:
            return 0.7 + min(age / 86400, 1.0) * 0.15
        return 0.85

    def validate(
        self,
        concept: FormedConcept,
        all_concepts: Optional[Dict[str, FormedConcept]] = None,
    ) -> ConceptValidationResult:
        source_ind = self._compute_source_independence(concept)
        neural_con = self._compute_neural_consensus(concept, all_concepts)
        temporal_st = self._compute_temporal_stability(concept)

        overall = (
            self.source_weight * source_ind
            + self.consensus_weight * neural_con
            + self.temporal_weight * temporal_st
        )

        flags: List[str] = []
        if source_ind < 0.3:
            flags.append("low_source_diversity")
        if neural_con < 0.3:
            flags.append("low_neural_consensus")
        if temporal_st < 0.3:
            flags.append("low_temporal_stability")
        if overall < 0.3:
            flags.append("low_confidence")
        if source_ind >= 0.8 and neural_con >= 0.7 and temporal_st >= 0.7:
            flags.append("highly_validated")

        return ConceptValidationResult(
            concept_id=concept.id,
            label=concept.label,
            source_independence=source_ind,
            neural_consensus=neural_con,
            temporal_stability=temporal_st,
            overall_confidence=overall,
            flags=flags,
        )

    def bulk_validate(
        self,
        concepts: Dict[str, FormedConcept],
    ) -> Dict[str, ConceptValidationResult]:
        results: Dict[str, ConceptValidationResult] = {}
        for cid, c in concepts.items():
            results[cid] = self.validate(c, concepts)
        return results
