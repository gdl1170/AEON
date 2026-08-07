from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Dict, List, Optional, Tuple

from core.dcf.models import CognitiveArtifact, TrustRecord

log = logging.getLogger("aeon.dcf.trust")


class TrustEngine:
    def __init__(self, config: object):
        self._config = config
        self._records: Dict[str, TrustRecord] = {}
        self._lock = Lock()
        self._decay = getattr(config, "trust_decay", 0.98)
        self._initial = getattr(config, "trust_initial", 0.5)
        self._min_score = getattr(config, "trust_min", 0.0)
        self._max_score = getattr(config, "trust_max", 1.0)

    def get_or_create(self, peer_id: str) -> TrustRecord:
        with self._lock:
            if peer_id not in self._records:
                self._records[peer_id] = TrustRecord(peer_id=peer_id, score=self._initial)
            return self._records[peer_id]

    def get_score(self, peer_id: str) -> float:
        return self.get_or_create(peer_id).score

    def get_record(self, peer_id: str) -> Optional[TrustRecord]:
        with self._lock:
            return self._records.get(peer_id)

    def update_after_interaction(
        self,
        peer_id: str,
        accuracy: float = 0.5,
        knowledge_quality: float = 0.5,
        coherence: float = 0.5,
        latency: float = 0.0,
        error: bool = False,
    ) -> float:
        record = self.get_or_create(peer_id)
        record.interactions += 1
        alpha = 1.0 / (1.0 + record.interactions)

        record.historical_accuracy += alpha * (accuracy - record.historical_accuracy)
        record.knowledge_quality += alpha * (knowledge_quality - record.knowledge_quality)
        record.coherence_score += alpha * (coherence - record.coherence_score)

        if error:
            record.error_rate += alpha * (1.0 - record.error_rate)
        else:
            record.error_rate += alpha * (0.0 - record.error_rate)

        if latency > 0:
            latency_score = max(0.0, min(1.0, 1.0 - (latency / 10.0)))
            record.latency_score += alpha * (latency_score - record.latency_score)

        old_score = record.score
        record.score = self._compute_score(record)
        record.score = max(self._min_score, min(self._max_score, record.score))
        record.last_updated = time.time()

        self._record_history(record, old_score)
        return record.score

    def update_from_artifact(self, peer_id: str, artifact: CognitiveArtifact, accepted: bool) -> float:
        if accepted:
            return self.update_after_interaction(
                peer_id=peer_id,
                accuracy=artifact.confidence,
                knowledge_quality=min(1.0, artifact.confidence * 1.1),
                coherence=artifact.confidence,
            )
        else:
            return self.update_after_interaction(
                peer_id=peer_id,
                accuracy=0.0,
                knowledge_quality=0.0,
                coherence=0.0,
                error=True,
            )

    def apply_decay(self, force: bool = False) -> Dict[str, float]:
        now = time.time()
        decays = {}
        with self._lock:
            for peer_id, record in self._records.items():
                elapsed = now - record.last_updated
                if force or elapsed > 3600:
                    decay_factor = self._decay ** (max(elapsed, 3600) / 3600)
                    old_score = record.score
                    record.score = max(self._min_score, old_score * decay_factor)
                    record.last_updated = now
                    decays[peer_id] = record.score
        return decays

    def weight_artifact(self, artifact: CognitiveArtifact) -> float:
        trust = self.get_score(artifact.source_id)
        return artifact.confidence * trust

    def get_all_scores(self) -> Dict[str, float]:
        with self._lock:
            return {pid: r.score for pid, r in self._records.items()}

    def get_statistics(self) -> dict:
        with self._lock:
            scores = [r.score for r in self._records.values()]
            if not scores:
                return {"avg": self._initial, "min": self._initial, "max": self._initial, "count": 0}
            return {
                "avg": sum(scores) / len(scores),
                "min": min(scores),
                "max": max(scores),
                "count": len(scores),
                "decay": self._decay,
            }

    def _compute_score(self, record: TrustRecord) -> float:
        return (
            0.30 * record.historical_accuracy
            + 0.25 * record.knowledge_quality
            + 0.20 * record.coherence_score
            + 0.10 * (1.0 - record.error_rate)
            + 0.10 * record.latency_score
            + 0.05 * record.reputation
        )

    def _record_history(self, record: TrustRecord, old_score: float):
        record.history.append({
            "timestamp": time.time(),
            "old_score": old_score,
            "new_score": record.score,
            "historical_accuracy": record.historical_accuracy,
            "knowledge_quality": record.knowledge_quality,
            "error_rate": record.error_rate,
        })
        if len(record.history) > 1000:
            record.history = record.history[-500:]

    def export_state(self) -> dict:
        return {pid: r.to_dict() for pid, r in self._records.items()}

    def import_state(self, data: dict):
        with self._lock:
            for peer_id, record_data in data.items():
                self._records[peer_id] = TrustRecord(**record_data)
