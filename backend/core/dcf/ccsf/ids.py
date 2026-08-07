from __future__ import annotations

import logging
import math
import statistics
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import (
    IntrusionEvent, IntrusionSeverity, IntrusionStatus,
    AnomalyScore, AuditEntry, AuditEventType,
)

log = logging.getLogger("aeon.ccsf.ids")


class IntrusionDetectionSystem:
    def __init__(self, config: CCSFConfig, trust_engine=None, sandbox=None):
        self._config = config
        self._trust_engine = trust_engine
        self._sandbox = sandbox
        self._message_counts: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=config.ids_max_messages_per_window)
        )
        self._artifact_rates: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=config.ids_max_messages_per_window)
        )
        self._baselines: Dict[str, Dict[str, float]] = {}
        self._anomalies: Dict[str, IntrusionEvent] = {}
        self._lock = Lock()

    def record_message(self, sender_id: str, message_type: str, payload_size: int = 0):
        now = time.time()
        with self._lock:
            self._message_counts[sender_id].append(now)
            self._artifact_rates[sender_id].append(now)
            self._update_baseline(sender_id, payload_size)

    def analyze_traffic(self, sender_id: str) -> Optional[IntrusionEvent]:
        now = time.time()
        with self._lock:
            window_start = now - self._config.ids_window_minutes * 60

            recent = [t for t in self._message_counts.get(sender_id, []) if t >= window_start]
            msg_count = len(recent)
            rate = msg_count / (self._config.ids_window_minutes * 60) if self._config.ids_window_minutes > 0 else 0

            artifact_recent = [t for t in self._artifact_rates.get(sender_id, []) if t >= window_start]
            artifact_rate = len(artifact_recent) / (self._config.ids_window_minutes * 60) if self._config.ids_window_minutes > 0 else 0

            scores: List[AnomalyScore] = []
            max_confidence = 0.0

            if msg_count > self._config.ids_max_messages_per_window:
                scores.append(AnomalyScore.MESSAGE_RATE)
                max_confidence = max(max_confidence, 0.8)

            if artifact_rate > self._config.ids_artifact_rate_threshold:
                scores.append(AnomalyScore.ARTIFACT_RATE)
                max_confidence = max(max_confidence, 0.7)

            baseline = self._baselines.get(sender_id)
            if baseline and baseline["count"] > 0:
                z_score = self._compute_z_score(rate, baseline["mean_rate"], baseline["std_rate"])
                if z_score > self._config.ids_deviation_threshold:
                    scores.append(AnomalyScore.BEHAVIORAL_DEVIATION)
                    max_confidence = max(max_confidence, min(0.95, z_score / 10.0))

            if self._trust_engine:
                trust_score = self._trust_engine.get_trust_score(sender_id)
                if trust_score < 0.3 and max_confidence > 0.5:
                    scores.append(AnomalyScore.TRUST_CORRELATION)

            if not scores:
                return None

            event = IntrusionEvent(
                event_id=f"ids-{sender_id}-{int(now * 1e6)}",
                source=sender_id,
                message_count=msg_count,
                message_rate=rate,
                artifact_rate=artifact_rate,
                anomaly_scores=scores,
                confidence=max_confidence,
                timestamp=now,
                status=IntrusionStatus.MONITORING,
            )

            if max_confidence >= 0.8:
                event.status = IntrusionStatus.ALERT
                if self._sandbox and self._config.threat_auto_quarantine:
                    self._sandbox.quarantine_peer(sender_id, reason=f"IDS alert: {[s.value for s in scores]}")
                    event.action_taken = "peer_quarantined"
                if self._trust_engine:
                    self._trust_engine.apply_penalty(sender_id, reason=f"IDS: {'; '.join(s.value for s in scores)}")
            elif max_confidence >= 0.5:
                event.status = IntrusionStatus.SUSPICIOUS

            self._anomalies[event.event_id] = event
            log.info("IDS alert for %s: rate=%.2f/s, scores=%s, conf=%.2f",
                     sender_id, rate, [s.value for s in scores], max_confidence)
            return event

    def _update_baseline(self, sender_id: str, payload_size: int):
        baseline = self._baselines.get(sender_id)
        if not baseline:
            self._baselines[sender_id] = {
                "count": 1,
                "mean_rate": 0.0,
                "std_rate": 0.0,
                "mean_size": float(payload_size),
                "std_size": 0.0,
                "updated_at": time.time(),
            }
            return

        n = baseline["count"] + 1
        recent_times = list(self._message_counts.get(sender_id, []))
        if len(recent_times) >= 2:
            intervals = [recent_times[i + 1] - recent_times[i] for i in range(len(recent_times) - 1)]
            if intervals:
                mean_rate = 1.0 / (statistics.mean(intervals) if statistics.mean(intervals) > 0 else 1)
                std_rate = statistics.stdev(intervals) if len(intervals) > 1 else 0
                std_rate = std_rate / (statistics.mean(intervals) ** 2) if statistics.mean(intervals) > 0 else 0
                baseline["mean_rate"] = mean_rate
                baseline["std_rate"] = std_rate
        baseline["count"] = n
        baseline["mean_size"] = ((baseline["mean_size"] * (n - 1)) + payload_size) / n

    def _compute_z_score(self, value: float, mean: float, std: float) -> float:
        if std == 0:
            return 0.0
        return abs(value - mean) / std

    def get_recent_events(self, limit: int = 50) -> List[IntrusionEvent]:
        with self._lock:
            events = sorted(self._anomalies.values(), key=lambda e: e.timestamp, reverse=True)
            return events[:limit]

    def get_statistics(self) -> dict:
        with self._lock:
            events = list(self._anomalies.values())
            return {
                "total_events": len(events),
                "alerts": sum(1 for e in events if e.status == IntrusionStatus.ALERT),
                "suspicious": sum(1 for e in events if e.status == IntrusionStatus.SUSPICIOUS),
                "monitoring": sum(1 for e in events if e.status == IntrusionStatus.MONITORING),
                "tracked_peers": len(self._baselines),
                "window_minutes": self._config.ids_window_minutes,
                "deviation_threshold": self._config.ids_deviation_threshold,
            }

    def export_state(self) -> dict:
        with self._lock:
            return {
                "baselines": dict(self._baselines),
                "anomalies": {k: v.to_dict() for k, v in self._anomalies.items()},
            }

    def import_state(self, data: dict):
        self._baselines.update(data.get("baselines", {}))
        for eid, edata in data.get("anomalies", {}).items():
            with self._lock:
                edata["anomaly_scores"] = [AnomalyScore(s) for s in edata.get("anomaly_scores", [])]
                self._anomalies[eid] = IntrusionEvent(**edata)
