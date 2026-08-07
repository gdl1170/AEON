from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.utils import safe_confidence

log = logging.getLogger("aeon")


@dataclass
class ConfidenceBreakdown:
    overall: float = 0.0
    semantic_similarity: float = 0.0
    retrieval_quality: float = 0.0
    source_count: float = 0.0
    source_quality: float = 0.0
    neuron_agreement: float = 0.0
    memory_strength: float = 0.0
    novelty_factor: float = 0.0
    context_coverage: float = 0.0
    reasoning_depth: float = 0.0
    kg_evidence: float = 0.0
    component_scores: Dict[str, float] = field(default_factory=dict)
    weights_used: Dict[str, float] = field(default_factory=dict)
    # Artifact-level confidence breakdown (additive, derived from the same
    # factors; never modifies `overall`).
    documentary_confidence: float = 0.0
    kg_confidence: float = 0.0
    inferential_confidence: float = 0.0
    response_confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall": round(self.overall, 4),
            "semantic_similarity": round(self.semantic_similarity, 4),
            "retrieval_quality": round(self.retrieval_quality, 4),
            "source_count": round(self.source_count, 4),
            "source_quality": round(self.source_quality, 4),
            "neuron_agreement": round(self.neuron_agreement, 4),
            "memory_strength": round(self.memory_strength, 4),
            "novelty_factor": round(self.novelty_factor, 4),
            "context_coverage": round(self.context_coverage, 4),
            "reasoning_depth": round(self.reasoning_depth, 4),
            "kg_evidence": round(self.kg_evidence, 4),
            "component_scores": {k: round(v, 4) for k, v in self.component_scores.items()},
            "documentary_confidence": round(self.documentary_confidence, 4),
            "kg_confidence": round(self.kg_confidence, 4),
            "inferential_confidence": round(self.inferential_confidence, 4),
            "response_confidence": round(self.response_confidence, 4),
        }


class ConfidenceEngine:
    """Multi-factor confidence estimation engine.

    Computes confidence from 8 independent signals, each weighted and combined
    using a weighted geometric mean to penalize weak dimensions more harshly
    than a simple arithmetic average.

    Formula:
        overall = (prod(f_i ^ w_i)) ^ (1 / sum(w_i))

    This ensures that a single very low factor drags the overall score down
    proportionally, while strong performance across all factors yields high
    confidence.
    """

    DEFAULT_WEIGHTS = {
        "semantic_similarity": 0.20,
        "retrieval_quality": 0.18,
        "source_count": 0.08,
        "source_quality": 0.12,
        "neuron_agreement": 0.10,
        "memory_strength": 0.08,
        "novelty_factor": 0.04,
        "context_coverage": 0.08,
        "kg_evidence": 0.12,
    }

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self._weights = weights or dict(self.DEFAULT_WEIGHTS)
        total = sum(self._weights.values())
        if total > 0:
            self._weights = {k: v / total for k, v in self._weights.items()}

    def compute(
        self,
        query_embedding: np.ndarray,
        memory_items: List[Any],
        activated_neuron_ids: Optional[List[str]] = None,
        engine: Optional[Any] = None,
        kg_nodes: Optional[List[Any]] = None,
        concepts: Optional[List[str]] = None,
        resolved_concepts: Optional[List[str]] = None,
        reasoning_output: Optional[Any] = None,
        sufficiency: Optional[Dict[str, Any]] = None,
        knowledge_status: str = "unknown",
        confidence_ceiling: float = 1.0,
        knowledge_available: bool = True,
    ) -> ConfidenceBreakdown:
        breakdown = ConfidenceBreakdown()

        breakdown.semantic_similarity = self._compute_semantic_similarity(
            query_embedding, memory_items
        )
        breakdown.retrieval_quality = self._compute_retrieval_quality(
            memory_items, sufficiency
        )
        breakdown.source_count = self._compute_source_count_factor(memory_items)
        breakdown.source_quality = self._compute_source_quality(memory_items)
        breakdown.neuron_agreement = self._compute_neuron_agreement(
            activated_neuron_ids, engine, query_embedding
        )
        breakdown.memory_strength = self._compute_memory_strength(memory_items)
        breakdown.novelty_factor = self._compute_novelty(memory_items)
        breakdown.context_coverage = self._compute_context_coverage(
            concepts, memory_items, kg_nodes
        )
        breakdown.kg_evidence = self._compute_kg_evidence(
            concepts, resolved_concepts, kg_nodes
        )

        if reasoning_output is not None:
            breakdown.reasoning_depth = self._compute_reasoning_depth(
                reasoning_output
            )

        component_scores = {
            "semantic_similarity": breakdown.semantic_similarity,
            "retrieval_quality": breakdown.retrieval_quality,
            "source_count": breakdown.source_count,
            "source_quality": breakdown.source_quality,
            "neuron_agreement": breakdown.neuron_agreement,
            "memory_strength": breakdown.memory_strength,
            "novelty_factor": breakdown.novelty_factor,
            "context_coverage": breakdown.context_coverage,
            "kg_evidence": breakdown.kg_evidence,
        }
        breakdown.component_scores = component_scores
        breakdown.weights_used = dict(self._weights)

        breakdown.overall = self._geometric_combine(component_scores)

        if reasoning_output is not None and hasattr(reasoning_output, 'confidence'):
            rc = safe_confidence(getattr(reasoning_output, 'confidence', 0.0))
            breakdown.overall = np.clip(
                breakdown.overall * 0.75 + rc * 0.25, 0.0, 0.99
            )

        if not knowledge_available:
            breakdown.overall = min(breakdown.overall, 0.15)

        breakdown.overall = min(breakdown.overall, confidence_ceiling)
        breakdown.overall = round(float(np.clip(breakdown.overall, 0.01, 0.99)), 4)

        # ── Artifact-level confidence (derived, additive, no effect on overall) ──
        breakdown.documentary_confidence = safe_confidence(
            breakdown.source_quality * 0.6 + breakdown.source_count * 0.4
        )
        breakdown.kg_confidence = safe_confidence(
            breakdown.kg_evidence * 0.7 + breakdown.context_coverage * 0.3
        )
        breakdown.inferential_confidence = safe_confidence(
            breakdown.reasoning_depth if reasoning_output is not None else 0.0
        )
        breakdown.response_confidence = breakdown.overall

        return breakdown

    def _geometric_combine(self, scores: Dict[str, float]) -> float:
        log_product = 0.0
        weight_sum = 0.0
        for factor, score in scores.items():
            w = self._weights.get(factor, 0.0)
            if w <= 0:
                continue
            clamped = max(score, 0.01)
            log_product += w * math.log(clamped)
            weight_sum += w

        if weight_sum <= 0:
            return 0.5

        return math.exp(log_product / weight_sum)

    def _compute_semantic_similarity(
        self, query_embedding: np.ndarray, memory_items: List[Any]
    ) -> float:
        if not memory_items or query_embedding is None:
            return 0.0

        q_norm = np.linalg.norm(query_embedding)
        if q_norm < 1e-8:
            return 0.0

        similarities = []
        for item in memory_items[:10]:
            item_emb = getattr(item, 'embedding', None)
            if item_emb is None:
                continue
            item_norm = np.linalg.norm(item_emb)
            if item_norm < 1e-8:
                continue
            sim = float(np.dot(query_embedding, item_emb) / (q_norm * item_norm))
            similarities.append(sim)

        if not similarities:
            return 0.0

        top_k = sorted(similarities, reverse=True)[:5]
        return float(np.clip(np.mean(top_k), 0.0, 1.0))

    def _compute_retrieval_quality(
        self, memory_items: List[Any], sufficiency: Optional[Dict]
    ) -> float:
        if not memory_items:
            return 0.0

        count_score = min(len(memory_items) / 5.0, 1.0)

        confidences = [
            safe_confidence(getattr(item, 'confidence', 0.5))
            for item in memory_items[:10]
        ]
        avg_conf = np.mean(confidences) if confidences else 0.0

        verified_count = sum(
            1 for item in memory_items[:10]
            if getattr(item, 'verified', False)
        )
        verified_ratio = verified_count / min(len(memory_items), 10)

        quality = (
            count_score * 0.3 +
            float(avg_conf) * 0.4 +
            verified_ratio * 0.3
        )
        return float(np.clip(quality, 0.0, 1.0))

    def _compute_source_count_factor(self, memory_items: List[Any]) -> float:
        n = len(memory_items)
        if n == 0:
            return 0.0
        if n >= 10:
            return 1.0
        return float(np.clip(0.1 + 0.09 * n, 0.0, 1.0))

    def _compute_source_quality(self, memory_items: List[Any]) -> float:
        if not memory_items:
            return 0.0

        qualities = []
        for item in memory_items[:10]:
            conf = safe_confidence(getattr(item, 'confidence', 0.5))
            verified = 1.0 if getattr(item, 'verified', False) else 0.0
            access = min(getattr(item, 'access_count', 1) / 10.0, 1.0)
            q = conf * 0.5 + verified * 0.3 + access * 0.2
            qualities.append(q)

        return float(np.clip(np.mean(qualities), 0.0, 1.0)) if qualities else 0.0

    def _compute_neuron_agreement(
        self,
        activated_ids: Optional[List[str]],
        engine: Optional[Any],
        query_embedding: np.ndarray,
    ) -> float:
        if not activated_ids or engine is None:
            return 0.0

        neurons = getattr(engine, 'neurons', {})
        if not neurons:
            return 0.5

        active_states = []
        for nid in activated_ids[:10]:
            neuron = neurons.get(nid)
            if neuron is None:
                continue
            state = getattr(neuron, 'internal_state', None)
            if state is not None:
                active_states.append(state)

        if len(active_states) < 2:
            return 0.0

        n = len(active_states)
        pairwise_sims = []
        for i in range(n):
            for j in range(i + 1, n):
                ni = np.linalg.norm(active_states[i])
                nj = np.linalg.norm(active_states[j])
                if ni < 1e-8 or nj < 1e-8:
                    continue
                sim = float(np.dot(active_states[i], active_states[j]) / (ni * nj))
                pairwise_sims.append(sim)

        if not pairwise_sims:
            return 0.5

        mean_agreement = float(np.mean(pairwise_sims))

        q_norm = np.linalg.norm(query_embedding)
        query_sims = []
        for state in active_states:
            s_norm = np.linalg.norm(state)
            if s_norm < 1e-8:
                continue
            sim = float(np.dot(query_embedding, state) / (q_norm * s_norm))
            query_sims.append(sim)

        query_alignment = float(np.mean(query_sims)) if query_sims else 0.0

        agreement = mean_agreement * 0.6 + query_alignment * 0.4
        return float(np.clip(agreement, 0.0, 1.0))

    def _compute_memory_strength(self, memory_items: List[Any]) -> float:
        if not memory_items:
            return 0.0

        strengths = []
        for item in memory_items[:10]:
            conf = safe_confidence(getattr(item, 'confidence', 0.5))
            status = getattr(item, 'status', None)
            status_bonus = 0.0
            if status is not None:
                status_str = str(status).lower()
                if 'confirmed' in status_str:
                    status_bonus = 0.3
                elif 'probable' in status_str:
                    status_bonus = 0.15

            age = time.time() - getattr(item, 'creation_time', time.time())
            recency = max(0.0, 1.0 - min(age / (86400 * 30), 1.0))

            s = conf * 0.5 + status_bonus + recency * 0.2
            strengths.append(s)

        return float(np.clip(np.mean(strengths), 0.0, 1.0)) if strengths else 0.0

    def _compute_novelty(self, memory_items: List[Any]) -> float:
        if not memory_items:
            return 0.0

        avg_conf = np.mean([
            safe_confidence(getattr(item, 'confidence', 0.5))
            for item in memory_items[:10]
        ])

        verified = sum(
            1 for item in memory_items[:10]
            if getattr(item, 'verified', False)
        )
        verified_ratio = verified / min(len(memory_items), 10)

        novelty = 1.0 - (float(avg_conf) * 0.5 + verified_ratio * 0.5)
        return float(np.clip(novelty, 0.0, 1.0))

    def _compute_context_coverage(
        self,
        concepts: Optional[List[str]],
        memory_items: List[Any],
        kg_nodes: Optional[List[Any]],
    ) -> float:
        if not concepts:
            return 0.0

        all_text = " ".join([
            str(getattr(item, 'content', '')) for item in memory_items[:10]
        ]).lower()

        if kg_nodes:
            kg_text = " ".join([
                str(getattr(node, 'label', '')) for node in kg_nodes[:20]
            ]).lower()
            all_text = all_text + " " + kg_text

        if not all_text.strip():
            return 0.2

        covered = sum(1 for c in concepts if c.lower() in all_text)
        return float(np.clip(covered / max(len(concepts), 1), 0.0, 1.0))

    def _compute_kg_evidence(
        self,
        concepts: Optional[List[str]],
        resolved_concepts: Optional[List[str]],
        kg_nodes: Optional[List[Any]],
    ) -> float:
        """Confidence from the Knowledge Graph: how much of the query was
        resolved to canonical, consolidated nodes with documentary
        evidence. Never inflated by memory defaults."""
        resolved = [c for c in (resolved_concepts or []) if c]
        if not resolved:
            return 0.0
        verified = 0
        documentary = 0
        for node in (kg_nodes or []):
            if not hasattr(node, "label"):
                continue
            if str(getattr(node, "label", "")).lower() not in {r.lower() for r in resolved}:
                continue
            if getattr(node, "verified", False):
                verified += 1
            sources = getattr(node, "sources", None) or []
            if any(s for s in sources):
                documentary += 1
        resolution = min(len(resolved) / max(len(concepts or []), 1), 1.0)
        verified_ratio = verified / max(len(resolved), 1)
        doc_ratio = documentary / max(len(resolved), 1)
        return float(np.clip(
            resolution * 0.4 + verified_ratio * 0.3 + doc_ratio * 0.3, 0.0, 1.0
        ))

    def _compute_reasoning_depth(self, reasoning_output: Any) -> float:
        confidence = safe_confidence(getattr(reasoning_output, 'confidence', 0.5))
        conclusion = str(getattr(reasoning_output, 'conclusion', ''))
        depth = 0.3
        if len(conclusion) > 100:
            depth = 0.7
        elif len(conclusion) > 50:
            depth = 0.5

        return float(np.clip(confidence * 0.6 + depth * 0.4, 0.0, 1.0))
