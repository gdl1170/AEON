from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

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


class MetaCognitiveMonitor:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.observations: List[CognitiveObservation] = []
        self.biases: List[BiasDetection] = []
        self._thresholds = {
            "reasoning_confidence": 0.3,
            "attention_salience": 0.1,
            "memory_relevance": 0.2,
            "decision_confidence": 0.4,
            "learning_rate": 0.01,
            "simulation_accuracy": 0.3,
        }

    def observe(self, process: str, metric: str, value: float,
                context: Dict = None) -> CognitiveObservation:
        threshold = self._thresholds.get(metric, 0.2)
        is_anomaly = value < threshold if "confidence" in metric or "accuracy" in metric else value > threshold
        obs = CognitiveObservation(
            id=str(uuid.uuid4())[:8], process=process, metric=metric,
            value=value, threshold=threshold, is_anomaly=is_anomaly,
            context=context or {},
        )
        self.observations.append(obs)
        if len(self.observations) > 1000:
            self.observations = self.observations[-500:]
        if is_anomaly:
            self._detect_bias(process, metric, value)
        return obs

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
