from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from models.state import Hypothesis, Observation, RealityState


class RealityAlignment:
    """Metacognitive system that distinguishes observation from interpretation,
    maintains hypothesis alternatives, and computes reality alignment."""

    def __init__(self, embed_fn: Callable = lambda x: np.zeros(64)) -> None:
        self.observations: List[Observation] = []
        self.hypotheses: Dict[str, Hypothesis] = {}
        self.alternative_groups: Dict[str, List[str]] = {}
        self.state = RealityState()
        self.embed_fn = embed_fn

        self._prediction_history: List[Dict] = []
        self._revision_history: List[Dict] = []

    # ── Layer: Reality → Observation ────────────────────────────────────────

    def record_observation(self, source: str, data: str,
                           confidence: float = 0.5,
                           reliability: float = 0.5) -> str:
        oid = str(uuid.uuid4())[:8]
        emb = self.embed_fn(data)
        obs = Observation(
            id=oid, source=source, timestamp=time.time(),
            data=data, embedding=emb,
            confidence=confidence, reliability=reliability,
        )
        self.observations.append(obs)
        self.state.total_observations += 1
        if len(self.observations) > 500:
            self.observations = self.observations[-300:]
        return oid

    def get_recent_observations(self, n: int = 20) -> List[Observation]:
        return sorted(
            self.observations, key=lambda o: o.timestamp, reverse=True,
        )[:n]

    # ── Layer: Hypothesis ────────────────────────────────────────────────────

    def create_hypothesis(self, statement: str,
                          supporting: Optional[List[str]] = None,
                          contradicting: Optional[List[str]] = None,
                          confidence: float = 0.3,
                          alternative_group: Optional[str] = None) -> str:
        hid = str(uuid.uuid4())[:8]
        hyp = Hypothesis(
            id=hid, statement=statement,
            supporting_evidence=supporting or [],
            contradicting_evidence=contradicting or [],
            confidence=confidence, status="active",
            alternative_group=alternative_group,
        )
        self.hypotheses[hid] = hyp
        self.state.active_hypotheses = len(self._get_active_hypotheses())

        if alternative_group:
            if alternative_group not in self.alternative_groups:
                self.alternative_groups[alternative_group] = []
            self.alternative_groups[alternative_group].append(hid)

        return hid

    def add_evidence(self, hypothesis_id: str,
                     evidence: str, supports: bool) -> None:
        hyp = self.hypotheses.get(hypothesis_id)
        if not hyp:
            return
        if supports:
            hyp.supporting_evidence.append(evidence)
            hyp.confidence = min(1.0, hyp.confidence + 0.08)
        else:
            hyp.contradicting_evidence.append(evidence)
            hyp.confidence = max(0.05, hyp.confidence - 0.12)
        hyp.last_tested = time.time()

    def test_hypothesis(self, hypothesis_id: str,
                        prediction: float, observation: float) -> float:
        hyp = self.hypotheses.get(hypothesis_id)
        if not hyp:
            return 0.0
        error = abs(prediction - observation)
        hyp.prediction_error = error
        hyp.last_tested = time.time()
        self._prediction_history.append({
            "hypothesis_id": hypothesis_id,
            "prediction": prediction,
            "observation": observation,
            "error": error,
            "time": time.time(),
        })
        if len(self._prediction_history) > 200:
            self._prediction_history = self._prediction_history[-100:]

        if error > 0.3:
            hyp.confidence = max(0.05, hyp.confidence - error * 0.2)
            self._revision_history.append({
                "type": "prediction_error",
                "hypothesis_id": hypothesis_id,
                "error": error,
                "time": time.time(),
            })
            self.state.concept_revisions += 1
        elif error < 0.1:
            hyp.confidence = min(1.0, hyp.confidence + 0.05)

        return error

    def get_alternatives(self, group_id: str) -> List[Hypothesis]:
        hids = self.alternative_groups.get(group_id, [])
        return [self.hypotheses[hid] for hid in hids if hid in self.hypotheses]

    def _get_active_hypotheses(self) -> List[Hypothesis]:
        return [h for h in self.hypotheses.values() if h.status == "active"]

    def retire_hypothesis(self, hypothesis_id: str) -> None:
        hyp = self.hypotheses.get(hypothesis_id)
        if hyp:
            hyp.status = "retired"
            self.state.active_hypotheses = len(self._get_active_hypotheses())

    # ── Reality Alignment Score ──────────────────────────────────────────────

    def compute_alignment(self, world_model_confidence: float,
                          concept_confidence: float,
                          prediction_error: float,
                          observation_count: int) -> float:
        if observation_count < 1:
            self.state.alignment_score = 0.5
            return 0.5

        wm_factor = world_model_confidence * 0.3
        concept_factor = concept_confidence * 0.2
        error_penalty = max(0.0, 1.0 - prediction_error * 2.0) * 0.3
        obs_factor = min(1.0, observation_count * 0.02) * 0.2

        alignment = wm_factor + concept_factor + error_penalty + obs_factor
        alignment = float(np.clip(alignment, 0.0, 1.0))
        self.state.alignment_score = alignment
        self.state.last_alignment_time = time.time()
        return alignment

    # ── Epistemic Openness Index ────────────────────────────────────────────

    def compute_epistemic_index(self, curiosity_score: float,
                                uncertainty: float,
                                alternative_count: int,
                                reflection_depth: float) -> float:
        curiosity_factor = curiosity_score * 0.25
        uncertainty_factor = uncertainty * 0.25
        alternative_factor = min(1.0, alternative_count * 0.15) * 0.25
        reflection_factor = reflection_depth * 0.25

        oe = curiosity_factor + uncertainty_factor + alternative_factor + reflection_factor
        oe = float(np.clip(oe, 0.0, 1.0))
        self.state.epistemic_index = oe
        return oe

    # ── Stability / Plasticity Balance ───────────────────────────────────────

    def compute_stability_plasticity(self, alignment: float,
                                     epistemic_index: float,
                                     concept_revision_rate: float) -> float:
        stability = alignment * 0.5
        plasticity = epistemic_index * 0.3 + concept_revision_rate * 0.2
        balance = plasticity - stability
        self.state.stability_plasticity = float(np.clip(balance, -1.0, 1.0))
        return self.state.stability_plasticity

    # ── Concept Revision Cycle ───────────────────────────────────────────────

    def review_concept(self, concept_id: str,
                       new_evidence_embedding: np.ndarray,
                       current_embedding: np.ndarray,
                       threshold: float = 0.3) -> Tuple[bool, float]:
        sim = float(np.dot(current_embedding, new_evidence_embedding) / (
            np.linalg.norm(current_embedding) * np.linalg.norm(new_evidence_embedding) + 1e-8
        ))
        contradiction = sim < threshold

        if contradiction:
            self._revision_history.append({
                "type": "concept_contradiction",
                "concept_id": concept_id,
                "similarity": sim,
                "time": time.time(),
            })
            self.state.concept_revisions += 1

        return contradiction, sim

    # ── Knowledge Status Tracking ────────────────────────────────────────────

    def classify_knowledge(self, confidence: float,
                           verification_count: int) -> str:
        if confidence > 0.7 and verification_count >= 3:
            return "confirmed"
        elif confidence > 0.4:
            return "probable"
        elif confidence > 0.15:
            return "uncertain"
        else:
            return "rejected"

    # ── State & History ──────────────────────────────────────────────────────

    def get_hypothesis_list(self) -> List[Dict]:
        return [
            {
                "id": hid,
                "statement": h.statement[:80],
                "confidence": round(h.confidence, 3),
                "status": h.status,
                "supporting": len(h.supporting_evidence),
                "contradicting": len(h.contradicting_evidence),
                "prediction_error": round(h.prediction_error, 3),
                "alternative_group": h.alternative_group,
            }
            for hid, h in self.hypotheses.items()
        ]

    def get_alternatives_summary(self) -> List[Dict]:
        groups = []
        for gid, hids in self.alternative_groups.items():
            hyps = [self.hypotheses[h] for h in hids if h in self.hypotheses]
            groups.append({
                "group_id": gid,
                "alternatives": [
                    {"id": h.id, "statement": h.statement[:60],
                     "confidence": round(h.confidence, 3)}
                    for h in hyps
                ],
            })
        return groups

    def get_predictive_errors(self, n: int = 20) -> List[Dict]:
        return self._prediction_history[-n:]

    def get_revision_history(self, n: int = 20) -> List[Dict]:
        return self._revision_history[-n:]

    def get_state(self) -> Dict:
        return {
            "state": {
                "total_observations": self.state.total_observations,
                "active_hypotheses": self.state.active_hypotheses,
                "alignment_score": round(self.state.alignment_score, 3),
                "world_model_confidence": round(self.state.world_model_confidence, 3),
                "epistemic_index": round(self.state.epistemic_index, 3),
                "concept_revisions": self.state.concept_revisions,
                "predictive_errors": round(self.state.predictive_errors, 3),
                "stability_plasticity": round(self.state.stability_plasticity, 3),
            },
            "active_hypotheses": self.get_hypothesis_list()[:20],
            "recent_revisions": self._revision_history[-5:],
            "alternative_groups": self.get_alternatives_summary(),
        }
