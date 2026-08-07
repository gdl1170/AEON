"""InferenceQualityScore: measures the quality of each inference/conclusion.

Composite score based on 7 factors:
- Evidence count
- Source independence
- Neuron agreement
- Inference depth
- Temporal stability
- Conflict presence
- Concept coverage
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from .evidence_graph import EvidenceGraph, EvidenceNode


@dataclass
class QualityBreakdown:
    evidence_count_score: float = 0.0
    source_independence_score: float = 0.0
    neuron_agreement_score: float = 0.0
    inference_depth_score: float = 0.0
    temporal_stability_score: float = 0.0
    conflict_penalty: float = 0.0
    concept_coverage_score: float = 0.0
    overall: float = 0.0
    weights: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evidence_count": round(self.evidence_count_score, 4),
            "source_independence": round(self.source_independence_score, 4),
            "neuron_agreement": round(self.neuron_agreement_score, 4),
            "inference_depth": round(self.inference_depth_score, 4),
            "temporal_stability": round(self.temporal_stability_score, 4),
            "conflict_penalty": round(self.conflict_penalty, 4),
            "concept_coverage": round(self.concept_coverage_score, 4),
            "overall": round(self.overall, 4),
        }


class InferenceQualityScorer:
    """Evaluates quality of inferences and conclusions."""

    WEIGHTS = {
        "evidence_count": 0.20,
        "source_independence": 0.18,
        "neuron_agreement": 0.15,
        "inference_depth": 0.12,
        "temporal_stability": 0.12,
        "conflict_penalty": 0.13,
        "concept_coverage": 0.10,
    }

    def score_inference(
        self,
        inference_basis_ids: List[str],
        graph: EvidenceGraph,
        inference_depth: int = 1,
        query_concepts: Optional[List[str]] = None,
        neuron_agreement: float = 0.5,
    ) -> QualityBreakdown:
        basis_nodes = [graph.get_node(nid) for nid in inference_basis_ids]
        basis_nodes = [n for n in basis_nodes if n is not None]

        breakdown = QualityBreakdown(weights=self.WEIGHTS.copy())

        breakdown.evidence_count_score = self._score_evidence_count(len(basis_nodes))
        breakdown.source_independence_score = self._score_source_independence(basis_nodes)
        breakdown.neuron_agreement_score = self._score_neuron_agreement(basis_nodes, neuron_agreement)
        breakdown.inference_depth_score = self._score_depth(inference_depth)
        breakdown.temporal_stability_score = self._score_temporal_stability(basis_nodes)
        breakdown.conflict_penalty = self._score_conflicts(basis_nodes, graph)
        breakdown.concept_coverage_score = self._score_concept_coverage(basis_nodes, query_concepts or [])

        weighted_sum = (
            breakdown.evidence_count_score * self.WEIGHTS["evidence_count"]
            + breakdown.source_independence_score * self.WEIGHTS["source_independence"]
            + breakdown.neuron_agreement_score * self.WEIGHTS["neuron_agreement"]
            + breakdown.inference_depth_score * self.WEIGHTS["inference_depth"]
            + breakdown.temporal_stability_score * self.WEIGHTS["temporal_stability"]
            + (1.0 - breakdown.conflict_penalty) * self.WEIGHTS["conflict_penalty"]
            + breakdown.concept_coverage_score * self.WEIGHTS["concept_coverage"]
        )

        breakdown.overall = max(0.01, min(0.99, weighted_sum))
        return breakdown

    def score_conclusion(
        self,
        graph: EvidenceGraph,
        inference_count: int,
        neuron_agreement: float,
        query_concepts: Optional[List[str]] = None,
        conflicts: Optional[List[Any]] = None,
    ) -> QualityBreakdown:
        breakdown = QualityBreakdown(weights=self.WEIGHTS.copy())

        breakdown.evidence_count_score = self._score_evidence_count(len(graph.nodes))
        breakdown.source_independence_score = self._score_source_independence(graph.nodes)
        breakdown.neuron_agreement_score = neuron_agreement
        depth = min(inference_count, 5)
        breakdown.inference_depth_score = self._score_depth(depth)
        breakdown.temporal_stability_score = self._score_temporal_stability(graph.nodes)
        breakdown.conflict_penalty = len(conflicts) * 0.15 if conflicts else 0.0
        breakdown.conflict_penalty = min(1.0, breakdown.conflict_penalty)
        breakdown.concept_coverage_score = self._score_concept_coverage(graph.nodes, query_concepts or [])

        weighted_sum = (
            breakdown.evidence_count_score * self.WEIGHTS["evidence_count"]
            + breakdown.source_independence_score * self.WEIGHTS["source_independence"]
            + breakdown.neuron_agreement_score * self.WEIGHTS["neuron_agreement"]
            + breakdown.inference_depth_score * self.WEIGHTS["inference_depth"]
            + breakdown.temporal_stability_score * self.WEIGHTS["temporal_stability"]
            + (1.0 - breakdown.conflict_penalty) * self.WEIGHTS["conflict_penalty"]
            + breakdown.concept_coverage_score * self.WEIGHTS["concept_coverage"]
        )

        breakdown.overall = max(0.01, min(0.99, weighted_sum))
        return breakdown

    @staticmethod
    def _score_evidence_count(count: int) -> float:
        if count == 0:
            return 0.0
        return min(1.0, 0.2 + 0.15 * math.log2(count + 1))

    @staticmethod
    def _score_source_independence(nodes: List[EvidenceNode]) -> float:
        if len(nodes) < 2:
            return 0.3 if nodes else 0.0
        sources = set(n.source_origin for n in nodes)
        source_types = set(n.source_type for n in nodes)
        diversity = len(sources) + len(source_types)
        return min(1.0, diversity * 0.2)

    @staticmethod
    def _score_neuron_agreement(nodes: List[EvidenceNode], global_agreement: float) -> float:
        if not nodes:
            return 0.0
        neuron_sets = [set(n.neuron_ids) for n in nodes if n.neuron_ids]
        if not neuron_sets:
            return global_agreement * 0.5
        all_neurons = set()
        for s in neuron_sets:
            all_neurons |= s
        if not all_neurons:
            return global_agreement * 0.5
        overlap_count = 0
        for i, s1 in enumerate(neuron_sets):
            for s2 in neuron_sets[i + 1:]:
                overlap_count += len(s1 & s2)
        max_possible = sum(len(s) for s in neuron_sets) or 1
        overlap_ratio = overlap_count / max_possible
        return min(1.0, global_agreement * 0.6 + overlap_ratio * 0.4)

    @staticmethod
    def _score_depth(depth: int) -> float:
        if depth <= 0:
            return 0.1
        return min(1.0, 0.3 + 0.17 * math.log2(depth + 1))

    @staticmethod
    def _score_temporal_stability(nodes: List[EvidenceNode]) -> float:
        if len(nodes) < 2:
            return 0.5
        timestamps = [n.timestamp for n in nodes]
        if max(timestamps) - min(timestamps) < 1.0:
            return 0.9
        spread = max(timestamps) - min(timestamps)
        recency = max(timestamps)
        age_penalty = max(0, (time.time() - recency) / 86400) * 0.02
        spread_score = 1.0 / (1.0 + spread / 3600)
        return max(0.1, min(1.0, spread_score - age_penalty))

    @staticmethod
    def _score_conflicts(nodes: List[EvidenceNode], graph: EvidenceGraph) -> float:
        node_ids = {n.id for n in nodes}
        conflict_count = 0
        for edge in graph.edges:
            if edge.relation == "contradicts":
                if edge.source_id in node_ids or edge.target_id in node_ids:
                    conflict_count += 1
        return min(1.0, conflict_count * 0.25)

    @staticmethod
    def _score_concept_coverage(nodes: List[EvidenceNode], query_concepts: List[str]) -> float:
        if not query_concepts:
            return 0.5
        covered = set()
        for n in nodes:
            covered.update(c.lower() for c in n.concepts)
        hits = sum(1 for c in query_concepts if c.lower() in covered)
        return hits / len(query_concepts) if query_concepts else 0.0
