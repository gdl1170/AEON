from __future__ import annotations

import logging
import math
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import TrustEvaluation, ThreatSeverity, AuditEntry, AuditEventType

log = logging.getLogger("aeon.ccsf.trust")


class TrustEngine:
    def __init__(self, config: CCSFConfig):
        self._config = config
        self._peer_scores: Dict[str, float] = {}
        self._evaluations: List[TrustEvaluation] = []
        self._lock = Lock()

    def get_trust_score(self, aeon_id: str) -> float:
        with self._lock:
            if aeon_id not in self._peer_scores:
                self._peer_scores[aeon_id] = self._config.trust_initial_score
            return self._peer_scores[aeon_id]

    def update_trust_score(
        self, aeon_id: str, delta: float, reason: str = "",
        severity: ThreatSeverity = ThreatSeverity.INFO,
    ) -> float:
        bounded = max(-1.0, min(1.0, delta))
        with self._lock:
            if aeon_id not in self._peer_scores:
                self._peer_scores[aeon_id] = self._config.trust_initial_score
            current = self._peer_scores[aeon_id]
            lr = self._config.trust_learning_rate
            adjustment = lr * bounded * (1.0 - current) if bounded > 0 else lr * bounded * current
            new_score = max(self._config.trust_min_score, min(self._config.trust_max_score, current + adjustment))
            self._peer_scores[aeon_id] = new_score

        evaluation = TrustEvaluation(
            peer_id=aeon_id,
            score=new_score,
            previous_score=current,
            delta=delta,
            reason=reason,
            severity=severity,
            timestamp=time.time(),
        )
        with self._lock:
            self._evaluations.append(evaluation)
        log.info("Trust %s -> %.4f (%.4f) [%s]", aeon_id, new_score, delta, reason)
        return new_score

    def apply_penalty(self, aeon_id: str, reason: str) -> float:
        return self.update_trust_score(
            aeon_id, -self._config.threat_reputation_penalty,
            reason=reason, severity=ThreatSeverity.HIGH,
        )

    def apply_reward(self, aeon_id: str, reason: str) -> float:
        return self.update_trust_score(
            aeon_id, self._config.trust_learning_rate,
            reason=reason, severity=ThreatSeverity.INFO,
        )

    def is_trusted(self, aeon_id: str, min_score: Optional[float] = None) -> bool:
        threshold = min_score if min_score is not None else 0.4
        return self.get_trust_score(aeon_id) >= threshold

    def decay_all(self):
        now = time.time()
        with self._lock:
            for peer_id in list(self._peer_scores.keys()):
                score = self._peer_scores[peer_id]
                if score > self._config.trust_initial_score:
                    new_score = max(
                        self._config.trust_initial_score,
                        score * self._config.trust_decay_factor,
                    )
                    self._peer_scores[peer_id] = new_score
        log.debug("Trust scores decayed by factor %.2f", self._config.trust_decay_factor)

    def get_evaluations(self, peer_id: Optional[str] = None, limit: int = 100) -> List[TrustEvaluation]:
        with self._lock:
            if peer_id:
                evals = [e for e in self._evaluations if e.peer_id == peer_id]
            else:
                evals = list(self._evaluations)
            return evals[-limit:]

    def get_all_scores(self) -> Dict[str, float]:
        with self._lock:
            return dict(self._peer_scores)

    def reset_peer(self, aeon_id: str):
        with self._lock:
            self._peer_scores[aeon_id] = self._config.trust_initial_score

    def get_statistics(self) -> dict:
        with self._lock:
            scores = list(self._peer_scores.values())
            return {
                "peers_count": len(scores),
                "average_score": sum(scores) / len(scores) if scores else 0.0,
                "min_score": min(scores) if scores else 0.0,
                "max_score": max(scores) if scores else 0.0,
                "evaluations_count": len(self._evaluations),
                "initial_score": self._config.trust_initial_score,
            }

    def export_state(self) -> dict:
        with self._lock:
            return {
                "peer_scores": dict(self._peer_scores),
                "evaluations": [e.to_dict() for e in self._evaluations[-1000:]],
            }

    def import_state(self, data: dict):
        with self._lock:
            self._peer_scores.update(data.get("peer_scores", {}))
            for e in data.get("evaluations", []):
                self._evaluations.append(TrustEvaluation(**e))
