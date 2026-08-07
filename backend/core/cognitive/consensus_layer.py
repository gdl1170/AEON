from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.utils import safe_confidence

log = logging.getLogger("aeon")


@dataclass
class NeuronVote:
    neuron_id: str
    specialization: str
    confidence: float
    weight: float
    similarity: float
    supports_answer: bool = True
    internal_state_norm: float = 0.0


@dataclass
class ConsensusResult:
    agreement_score: float = 0.0
    vote_count: int = 0
    total_neurons: int = 0
    majority_specialization: str = ""
    specialization_distribution: Dict[str, int] = field(default_factory=dict)
    conflict_detected: bool = False
    minority_opinions: List[str] = field(default_factory=list)
    confidence_boost: float = 0.0
    votes: List[NeuronVote] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agreement_score": round(self.agreement_score, 4),
            "vote_count": self.vote_count,
            "total_neurons": self.total_neurons,
            "majority_specialization": self.majority_specialization,
            "specialization_distribution": self.specialization_distribution,
            "conflict_detected": self.conflict_detected,
            "minority_opinions": self.minority_opinions,
            "confidence_boost": round(self.confidence_boost, 4),
        }


class ConsensusLayer:
    """Consensus mechanism for neuron voting and agreement.

    Uses the activated neurons' internal states and specializations to:
    1. Measure pairwise agreement via cosine similarity
    2. Detect specialization diversity
    3. Identify minority opinions (low-agreement neurons)
    4. Compute a confidence boost from high agreement
    """

    def __init__(self, conflict_threshold: float = 0.3, boost_scale: float = 0.15):
        self._conflict_threshold = conflict_threshold
        self._boost_scale = boost_scale

    def evaluate(
        self,
        activated_neuron_ids: List[str],
        engine: Any,
        query_embedding: np.ndarray,
    ) -> ConsensusResult:
        result = ConsensusResult()
        result.total_neurons = len(getattr(engine, 'neurons', {}))

        if not activated_neuron_ids or engine is None:
            return result

        neurons = getattr(engine, 'neurons', {})
        votes = self._collect_votes(activated_neuron_ids, neurons, query_embedding)
        result.votes = votes
        result.vote_count = len(votes)

        if len(votes) < 2:
            result.agreement_score = 0.5
            result.confidence_boost = 0.0
            return result

        agreement, conflicts = self._compute_pairwise_agreement(votes)
        result.agreement_score = agreement
        result.conflict_detected = conflicts

        result.specialization_distribution = self._count_specializations(votes)
        result.majority_specialization = (
            max(result.specialization_distribution, key=result.specialization_distribution.get)
            if result.specialization_distribution
            else ""
        )

        result.minority_opinions = self._find_minorities(votes, agreement)

        result.confidence_boost = self._compute_boost(agreement, len(votes), conflicts)

        return result

    def _collect_votes(
        self,
        neuron_ids: List[str],
        neurons: Dict[str, Any],
        query_embedding: np.ndarray,
    ) -> List[NeuronVote]:
        votes = []
        q_norm = np.linalg.norm(query_embedding)
        if q_norm < 1e-8:
            return votes

        for nid in neuron_ids:
            neuron = neurons.get(nid)
            if neuron is None:
                continue

            state = getattr(neuron, 'internal_state', None)
            if state is None:
                continue

            s_norm = np.linalg.norm(state)
            if s_norm < 1e-8:
                continue

            sim = float(np.dot(query_embedding, state) / (q_norm * s_norm))

            vote = NeuronVote(
                neuron_id=nid,
                specialization=getattr(neuron, 'specialization', 'general'),
                confidence=safe_confidence(getattr(neuron, 'confidence', 0.5)),
                weight=float(getattr(neuron, 'weight', 0.5)),
                similarity=sim,
                supports_answer=sim > 0.1,
                internal_state_norm=float(s_norm),
            )
            votes.append(vote)

        return votes

    def _compute_pairwise_agreement(
        self, votes: List[NeuronVote]
    ) -> Tuple[float, bool]:
        n = len(votes)
        if n < 2:
            return 0.5, False

        sims = []
        for i in range(n):
            for j in range(i + 1, n):
                sim = self._vote_similarity(votes[i], votes[j])
                sims.append(sim)

        if not sims:
            return 0.5, False

        agreement = float(np.mean(sims))
        min_sim = float(np.min(sims))
        has_conflict = min_sim < self._conflict_threshold

        return agreement, has_conflict

    def _vote_similarity(self, a: NeuronVote, b: NeuronVote) -> float:
        sim_bonus = (a.similarity + b.similarity) / 2.0 * 0.4

        spec_match = 1.0 if a.specialization == b.specialization else 0.3

        conf_sim = 1.0 - abs(a.confidence - b.confidence)

        weight_factor = min(a.weight, b.weight) / max(a.weight, b.weight, 0.01)

        return float(np.clip(
            sim_bonus + spec_match * 0.3 + conf_sim * 0.2 + weight_factor * 0.1,
            0.0, 1.0,
        ))

    def _count_specializations(self, votes: List[NeuronVote]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for v in votes:
            counts[v.specialization] = counts.get(v.specialization, 0) + 1
        return counts

    def _find_minorities(
        self, votes: List[NeuronVote], mean_agreement: float
    ) -> List[str]:
        minorities = []
        for v in votes:
            if v.confidence < 0.3 or v.similarity < 0.0:
                minorities.append(f"{v.neuron_id} ({v.specialization}): conf={v.confidence:.2f}, sim={v.similarity:.2f}")
        return minorities

    def _compute_boost(
        self, agreement: float, n_votes: int, has_conflict: bool
    ) -> float:
        if has_conflict:
            return 0.0

        scale = min(n_votes / 6.0, 1.0)
        boost = agreement * self._boost_scale * scale
        return float(np.clip(boost, 0.0, self._boost_scale))
