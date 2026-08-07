from __future__ import annotations

import logging
import time
from collections import deque
from threading import Lock
from typing import Dict, List, Optional

from core.dcf.models import DCFMetricsSnapshot

log = logging.getLogger("aeon.dcf.metrics")


class DistributedMetrics:
    def __init__(self):
        self._lock = Lock()
        self._start_time = time.time()
        self._current = DCFMetricsSnapshot()

        self._latency_history: deque = deque(maxlen=1000)
        self._trust_history: deque = deque(maxlen=1000)
        self._throughput_history: deque = deque(maxlen=360)
        self._error_history: deque = deque(maxlen=1000)

    def record_peer_online(self, delta: int = 1):
        with self._lock:
            self._current.peers_online += delta

    def record_peer_total(self, delta: int = 1):
        with self._lock:
            self._current.peers_total += delta

    def record_artifact_shared(self):
        with self._lock:
            self._current.artifacts_shared += 1

    def record_artifact_accepted(self):
        with self._lock:
            self._current.artifacts_accepted += 1

    def record_artifact_rejected(self):
        with self._lock:
            self._current.artifacts_rejected += 1

    def record_message_sent(self):
        with self._lock:
            self._current.messages_sent += 1

    def record_message_received(self):
        with self._lock:
            self._current.messages_received += 1

    def record_sync_completed(self):
        with self._lock:
            self._current.syncs_completed += 1

    def record_sync_failed(self):
        with self._lock:
            self._current.syncs_failed += 1

    def record_trust_update(self):
        with self._lock:
            self._current.trust_updates += 1

    def record_error(self):
        with self._lock:
            self._current.errors_total += 1

    def record_latency(self, latency: float):
        with self._lock:
            self._latency_history.append(latency)
            if self._latency_history:
                self._current.avg_latency = sum(self._latency_history) / len(self._latency_history)

    def record_trust(self, score: float):
        with self._lock:
            self._trust_history.append(score)
            if self._trust_history:
                self._current.avg_trust = sum(self._trust_history) / len(self._trust_history)

    def record_bandwidth(self, bytes_count: int):
        with self._lock:
            self._current.bandwidth_used += bytes_count

    def record_trust_scores(self, scores: Dict[str, float]):
        if scores:
            avg = sum(scores.values()) / len(scores)
            self.record_trust(avg)

    def get_snapshot(self) -> DCFMetricsSnapshot:
        with self._lock:
            snap = DCFMetricsSnapshot(
                timestamp=time.time(),
                peers_online=self._current.peers_online,
                peers_total=self._current.peers_total,
                artifacts_shared=self._current.artifacts_shared,
                artifacts_accepted=self._current.artifacts_accepted,
                artifacts_rejected=self._current.artifacts_rejected,
                messages_sent=self._current.messages_sent,
                messages_received=self._current.messages_received,
                syncs_completed=self._current.syncs_completed,
                syncs_failed=self._current.syncs_failed,
                trust_updates=self._current.trust_updates,
                errors_total=self._current.errors_total,
                avg_latency=self._current.avg_latency,
                avg_trust=self._current.avg_trust,
                bandwidth_used=self._current.bandwidth_used,
                uptime=time.time() - self._start_time,
            )
            return snap

    def get_history(self, metric: str, limit: int = 100) -> List[float]:
        histories = {
            "latency": self._latency_history,
            "trust": self._trust_history,
            "throughput": self._throughput_history,
            "errors": self._error_history,
        }
        q = histories.get(metric)
        if q:
            return list(q)[-limit:]
        return []

    def get_statistics(self) -> dict:
        snap = self.get_snapshot()
        return snap.to_dict()

    def reset(self):
        with self._lock:
            self._current = DCFMetricsSnapshot()
            self._latency_history.clear()
            self._trust_history.clear()
            self._throughput_history.clear()
            self._error_history.clear()
            self._start_time = time.time()
