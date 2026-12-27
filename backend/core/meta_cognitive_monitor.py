from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List

import numpy as np


class CognitiveProcess(str, Enum):
    REASONING = "reasoning"
    ATTENTION = "attention"
    MEMORY_RETRIEVAL = "memory_retrieval"
    LEARNING = "learning"
    SIMULATION = "simulation"
    DECISION_MAKING = "decision_making"
    PLANNING = "planning"
    CREATIVITY = "creativity"


class BiasType(str, Enum):
    CONFIRMATION = "confirmation"
    AVAILABILITY = "availability"
    ANCHORING = "anchoring"
    OVERCONFIDENCE = "overconfidence"
    RECENCY = "recency"
    FREQUENCY = "frequency"
    SIMILARITY = "similarity"
    STATUS_QUO = "status_quo"


@dataclass
class CognitiveObservation:
    id: str
    process: str
    metric: str
    value: float
    threshold: float
    is_anomaly: bool
    timestamp: float = field(default_factory=time.time)
    context: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "process": self.process,
            "metric": self.metric, "value": round(self.value, 3),
            "threshold": round(self.threshold, 3),
            "anomaly": self.is_anomaly,
        }


@dataclass
class BiasDetection:
    id: str
    bias_type: str
    confidence: float
    evidence: List[str]
    affected_process: str
    severity: float
    timestamp: float = field(default_factory=time.time)
    mitigation: str = ""

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "type": self.bias_type,
            "confidence": round(self.confidence, 3),
            "severity": round(self.severity, 3),
            "affected": self.affected_process,
            "evidence": self.evidence[:3],
            "mitigation": self.mitigation[:80] if self.mitigation else "",
        }


#: The seven bias detectors run on every question. Each is computed from what
#: retrieval and reasoning actually produced; see ``assess_interaction``.
BIAS_DETECTORS: Dict[str, str] = {
    BiasType.OVERCONFIDENCE.value:
        "reasoning confidence exceeds retrieved support (items/3 x mean confidence) by more than 0.4",
    BiasType.AVAILABILITY.value:
        "at least 80% of 2+ retrieved items come from one source",
    BiasType.ANCHORING.value:
        "the best retrieved item beats the second by at least 0.25 cosine",
    BiasType.RECENCY.value:
        "at least 80% of 3+ retrieved items are in the newest quarter of 8+ memory items",
    BiasType.FREQUENCY.value:
        "at least 50% of the last 5+ questions are near-duplicates (cosine >= 0.9) of this one",
    BiasType.SIMILARITY.value:
        "items were retrieved although their mean cosine with the question is below 0.3",
    BiasType.CONFIRMATION.value:
        "3+ retrieved items agree with each other (mean pairwise cosine >= 0.85) and none has low confidence",
}


class MetaCognitiveMonitor:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.observations: List[CognitiveObservation] = []
        self.biases: List[BiasDetection] = []
        self.last_assessment: Dict[str, Dict[str, Any]] = {}
        self.assessments: int = 0
        self._thresholds = {
            "reasoning_confidence": 0.3,
            "attention_salience": 0.1,
            "memory_relevance": 0.2,
            "decision_confidence": 0.4,
            "learning_rate": 0.01,
            "simulation_accuracy": 0.3,
        }

    def observe(self, process: str, metric: str, value: float,
                context: Dict = None, detect_bias: bool = True) -> CognitiveObservation:
        threshold = self._thresholds.get(metric, 0.2)
        low_is_bad = "confidence" in metric or "accuracy" in metric or "relevance" in metric
        is_anomaly = value < threshold if low_is_bad else value > threshold
        obs = CognitiveObservation(
            id=str(uuid.uuid4())[:8], process=process, metric=metric,
            value=value, threshold=threshold, is_anomaly=is_anomaly,
            context=context or {},
        )
        self.observations.append(obs)
        if len(self.observations) > 1000:
            self.observations = self.observations[-500:]
        if is_anomaly and detect_bias:
            self._detect_bias(process, metric, value)
        return obs

    def assess_interaction(self, signals: Dict[str, Any]) -> List[BiasDetection]:
        """Run the seven detectors on the signals of one question.

        A detector without enough signal reports ``evaluated: False`` instead of
        a score, so "no data" is never shown as "no bias".
        """
        sims = [float(s) for s in signals.get("similarities", [])]
        sources = [str(s) for s in signals.get("sources", [])]
        confidences = [float(c) for c in signals.get("confidences", [])]
        pairwise = signals.get("pairwise_mean")
        newest_share = signals.get("newest_share")
        memory_size = int(signals.get("memory_size", 0))
        repeat_share = signals.get("repeat_share")
        history_size = int(signals.get("history_size", 0))
        reasoning_conf = signals.get("reasoning_confidence")

        results: Dict[str, Dict[str, Any]] = {}

        def record(kind: str, evaluated: bool, score: float, fired: bool, evidence: str) -> None:
            results[kind] = {
                "evaluated": evaluated,
                "score": round(float(score), 3) if evaluated else None,
                "fired": bool(fired and evaluated),
                "evidence": evidence if evaluated else "not enough signal",
            }

        if reasoning_conf is not None:
            support = min(1.0, len(sims) / 3.0) * (float(np.mean(confidences)) if confidences else 0.0)
            gap = float(reasoning_conf) - support
            record(BiasType.OVERCONFIDENCE.value, True, max(0.0, gap), gap > 0.4,
                   f"reasoning confidence {float(reasoning_conf):.2f} against support {support:.2f}")
        else:
            record(BiasType.OVERCONFIDENCE.value, False, 0.0, False, "")

        if len(sources) >= 2:
            share = max(sources.count(s) for s in set(sources)) / len(sources)
            record(BiasType.AVAILABILITY.value, True, share, share >= 0.8,
                   f"{share:.0%} of {len(sources)} items from one source")
        else:
            record(BiasType.AVAILABILITY.value, False, 0.0, False, "")

        if len(sims) >= 2:
            ranked = sorted(sims, reverse=True)
            lead = ranked[0] - ranked[1]
            record(BiasType.ANCHORING.value, True, max(0.0, lead), lead >= 0.25,
                   f"best item leads the second by {lead:.2f}")
        else:
            record(BiasType.ANCHORING.value, False, 0.0, False, "")

        if newest_share is not None and len(sims) >= 3 and memory_size >= 8:
            record(BiasType.RECENCY.value, True, float(newest_share), float(newest_share) >= 0.8,
                   f"{float(newest_share):.0%} of items in the newest quarter of {memory_size}")
        else:
            record(BiasType.RECENCY.value, False, 0.0, False, "")

        if repeat_share is not None and history_size >= 5:
            record(BiasType.FREQUENCY.value, True, float(repeat_share), float(repeat_share) >= 0.5,
                   f"{float(repeat_share):.0%} of the last {history_size} questions repeat this one")
        else:
            record(BiasType.FREQUENCY.value, False, 0.0, False, "")

        if sims:
            mean_sim = float(np.mean(sims))
            record(BiasType.SIMILARITY.value, True, max(0.0, 1.0 - mean_sim), mean_sim < 0.3,
                   f"mean cosine of retrieved items {mean_sim:.2f}")
        else:
            record(BiasType.SIMILARITY.value, False, 0.0, False, "")

        if pairwise is not None and len(sims) >= 3:
            one_sided = not any(c < 0.3 for c in confidences)
            record(BiasType.CONFIRMATION.value, True, float(pairwise),
                   float(pairwise) >= 0.85 and one_sided,
                   f"mean pairwise cosine {float(pairwise):.2f}, one-sided={one_sided}")
        else:
            record(BiasType.CONFIRMATION.value, False, 0.0, False, "")

        self.last_assessment = results
        self.assessments += 1
        detections: List[BiasDetection] = []
        for kind, outcome in results.items():
            if not outcome["fired"]:
                continue
            detections.append(BiasDetection(
                id=str(uuid.uuid4())[:8], bias_type=kind,
                confidence=min(1.0, outcome["score"]),
                evidence=[outcome["evidence"]],
                affected_process=str(signals.get("process", "memory_retrieval")),
                severity=min(1.0, outcome["score"]),
                mitigation=self._suggest_mitigation(kind, "interaction"),
            ))
        self.biases.extend(detections)
        if len(self.biases) > 200:
            self.biases = self.biases[-100:]
        return detections

    def _detect_bias(self, process: str, metric: str, value: float) -> None:
        bias_type = BiasType.OVERCONFIDENCE
        evidence = [f"Anomalous {metric}={value:.2f} in {process}"]
        severity = min(1.0, abs(value - 0.5) * 2)

        if "confidence" in metric and value > 0.9:
            bias_type = BiasType.OVERCONFIDENCE
        elif metric == "attention_salience" and value > 0.8:
            bias_type = BiasType.AVAILABILITY
        elif "learning_rate" in metric and value < 0.01:
            bias_type = BiasType.STATUS_QUO

        bias = BiasDetection(
            id=str(uuid.uuid4())[:8], bias_type=bias_type.value,
            confidence=min(1.0, severity * 0.8), evidence=evidence,
            affected_process=process, severity=severity,
            mitigation=self._suggest_mitigation(bias_type.value, process),
        )
        self.biases.append(bias)
        if len(self.biases) > 200:
            self.biases = self.biases[-100:]

    def _suggest_mitigation(self, bias_type: str, process: str) -> str:
        mitigations = {
            "overconfidence": "Seek contradictory evidence, reduce confidence weighting",
            "confirmation": "Actively search for disconfirming information",
            "availability": "Use base rates, consider less accessible information",
            "anchoring": "Consider alternative reference points",
            "recency": "Weight historical data more evenly",
            "frequency": "Check whether a repeated question should be answered from new evidence",
            "similarity": "Do not rely on weakly similar items; report the gap instead",
            "status_quo": "Consider opportunity cost of inaction",
        }
        return mitigations.get(bias_type, "Self-calibrate through reflection")

    def get_recent_observations(self, limit: int = 20) -> List[CognitiveObservation]:
        return sorted(self.observations, key=lambda o: o.timestamp, reverse=True)[:limit]

    def get_active_biases(self, min_severity: float = 0.3) -> List[BiasDetection]:
        return [b for b in self.biases if b.severity >= min_severity]

    def get_cognitive_health(self) -> Dict:
        recent = self.get_recent_observations(100)
        anomalies = [o for o in recent if o.is_anomaly]
        return {
            "total_observations": len(self.observations),
            "recent_anomalies": len(anomalies),
            "anomaly_rate": round(len(anomalies) / max(1, len(recent)), 3),
            "active_biases": len(self.get_active_biases()),
            "bias_types": {b.bias_type: len([x for x in self.biases if x.bias_type == b.bias_type])
                          for b in self.biases},
            "process_health": {
                p: round(1.0 - len([o for o in self.observations if o.process == p and o.is_anomaly]) / max(1, len([o for o in self.observations if o.process == p])), 3)
                for p in set(o.process for o in self.observations)
            },
            "recent_biases": [b.to_dict() for b in self.biases[-5:]],
        }

    def get_state(self) -> Dict:
        return self.get_cognitive_health()
