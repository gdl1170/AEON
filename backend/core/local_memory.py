from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class ActivationRecord:
    timestamp: float
    input_signal_hash: str
    confidence: float
    duration_ms: float
    error: float = 0.0
    success: bool = False


@dataclass
class ErrorRecord:
    timestamp: float
    error_value: float
    context: str
    recovered: bool = False


@dataclass
class SuccessRecord:
    timestamp: float
    outcome: str
    confidence_gain: float


@dataclass
class LocalMemory:
    neuron_id: str
    last_activations: List[ActivationRecord] = field(default_factory=list)
    errors: List[ErrorRecord] = field(default_factory=list)
    successes: List[SuccessRecord] = field(default_factory=list)
    usage_frequency: float = 0.0
    total_activations: int = 0
    total_errors: int = 0
    total_successes: int = 0
    concept_counts: Dict[str, int] = field(default_factory=dict)
    synthetic_history: List[str] = field(default_factory=list)

    _max_activations: int = 100
    _max_errors: int = 50
    _max_successes: int = 50
    _max_history: int = 30
    _decay_rate: float = 0.95

    def record_activation(self, input_vector: np.ndarray, confidence: float,
                          duration_ms: float, error: float = 0.0) -> None:
        self.total_activations += 1
        signal_hash = str(hash(input_vector.tobytes()))[:12]
        record = ActivationRecord(
            timestamp=time.time(),
            input_signal_hash=signal_hash,
            confidence=confidence,
            duration_ms=duration_ms,
            error=error,
            success=error < 0.3,
        )
        self.last_activations.append(record)
        if len(self.last_activations) > self._max_activations:
            self.last_activations = self.last_activations[-self._max_activations:]

        freq_window = self.last_activations[-20:]
        recent = sum(1 for a in freq_window if a.timestamp > time.time() - 60.0)
        self.usage_frequency = self.usage_frequency * self._decay_rate + recent * 0.05
        self.usage_frequency = min(1.0, self.usage_frequency)

        if record.success:
            self.total_successes += 1
        else:
            self.total_errors += 1

        self.synthetic_history.append(
            f"ACTIVATE:{confidence:.2f}/err:{error:.2f} @ {time.strftime('%H:%M:%S')}"
        )
        if len(self.synthetic_history) > self._max_history:
            self.synthetic_history = self.synthetic_history[-self._max_history:]

    def record_error(self, error_value: float, context: str = "") -> None:
        self.errors.append(ErrorRecord(
            timestamp=time.time(),
            error_value=error_value,
            context=context[:80],
            recovered=False,
        ))
        if len(self.errors) > self._max_errors:
            self.errors = self.errors[-self._max_errors:]
        self.synthetic_history.append(f"ERROR:{error_value:.2f} ctx:{context[:40]}")
        if len(self.synthetic_history) > self._max_history:
            self.synthetic_history = self.synthetic_history[-self._max_history:]

    def record_success(self, outcome: str, confidence_gain: float) -> None:
        self.successes.append(SuccessRecord(
            timestamp=time.time(),
            outcome=outcome[:100],
            confidence_gain=confidence_gain,
        ))
        if len(self.successes) > self._max_successes:
            self.successes = self.successes[-self._max_successes:]
        self.synthetic_history.append(f"SUCCESS:{outcome[:40]} +{confidence_gain:.2f}")
        if len(self.synthetic_history) > self._max_history:
            self.synthetic_history = self.synthetic_history[-self._max_history:]

    def record_concept(self, concept: str) -> None:
        self.concept_counts[concept] = self.concept_counts.get(concept, 0) + 1

    def get_frequency(self) -> float:
        recent = [a for a in self.last_activations
                  if a.timestamp > time.time() - 300.0]
        return len(recent) / max(sum(1 for a in self.last_activations), 1)

    def get_top_concepts(self, n: int = 5) -> List[Tuple[str, int]]:
        sorted_concepts = sorted(
            self.concept_counts.items(), key=lambda x: -x[1]
        )
        return sorted_concepts[:n]

    def get_error_rate(self, window_seconds: float = 300.0) -> float:
        recent = [a for a in self.last_activations
                  if a.timestamp > time.time() - window_seconds]
        if not recent:
            return 0.0
        return sum(1 for a in recent if a.error > 0.3) / len(recent)

    def get_success_rate(self, window_seconds: float = 300.0) -> float:
        recent = [a for a in self.last_activations
                  if a.timestamp > time.time() - window_seconds]
        if not recent:
            return 0.0
        return sum(1 for a in recent if a.success) / len(recent)

    def get_synthetic_summary(self) -> str:
        if not self.synthetic_history:
            return "No history yet."
        return " | ".join(self.synthetic_history[-10:])

    def get_state(self) -> Dict:
        return {
            "neuron_id": self.neuron_id,
            "usage_frequency": round(self.usage_frequency, 4),
            "total_activations": self.total_activations,
            "total_errors": self.total_errors,
            "total_successes": self.total_successes,
            "recent_activations": len(self.last_activations),
            "recent_errors": len(self.errors),
            "recent_successes": len(self.successes),
            "top_concepts": self.get_top_concepts(5),
            "error_rate": round(self.get_error_rate(), 4),
            "success_rate": round(self.get_success_rate(), 4),
            "synthetic_summary": self.get_synthetic_summary(),
        }

    def integrate(self, other: LocalMemory) -> None:
        self.total_activations += other.total_activations
        self.total_errors += other.total_errors
        self.total_successes += other.total_successes
        for concept, count in other.concept_counts.items():
            self.concept_counts[concept] = self.concept_counts.get(concept, 0) + count
        self.usage_frequency = max(self.usage_frequency, other.usage_frequency)
