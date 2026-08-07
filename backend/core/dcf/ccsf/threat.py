from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import (
    ThreatEvent, ThreatSeverity, ThreatStatus, ThreatIndicator,
    IndicatorType, AuditEntry, AuditEventType,
)

log = logging.getLogger("aeon.ccsf.threat")


class ThreatDetector:
    def __init__(self, config: CCSFConfig, trust_engine=None, sandbox=None):
        self._config = config
        self._trust_engine = trust_engine
        self._sandbox = sandbox
        self._threats: Dict[str, ThreatEvent] = {}
        self._indicators: Dict[str, ThreatIndicator] = {}
        self._lock = Lock()

    def analyze_message(
        self, sender_id: str, message_type: str, payload: Dict[str, Any],
    ) -> ThreatEvent:
        confidence = 0.0
        reasons: List[str] = []

        checks = [
            self._check_rate_anomaly,
            self._check_payload_anomaly,
            self._check_trust_anomaly,
            self._check_reputation,
        ]

        for check in checks:
            try:
                conf, reason = check(sender_id, message_type, payload)
                if conf > 0:
                    confidence = max(confidence, conf)
                    reasons.append(reason)
            except Exception as exc:
                log.debug("Threat check error: %s", exc)

        event_type = ThreatSeverity.INFO
        if confidence >= self._config.threat_confidence_threshold:
            event_type = ThreatSeverity.CRITICAL if confidence >= 0.9 else (
                ThreatSeverity.HIGH if confidence >= 0.8 else ThreatSeverity.MEDIUM
            )

        event = ThreatEvent(
            event_id=f"thr-{sender_id}-{int(time.time() * 1e6)}",
            source=sender_id,
            threat_type=message_type,
            severity=event_type,
            confidence=confidence,
            details=payload,
            indicators=reasons,
            timestamp=time.time(),
            status=ThreatStatus.DETECTED if confidence > 0 else ThreatStatus.CLEARED,
        )

        if event.status == ThreatStatus.DETECTED:
            with self._lock:
                self._threats[event.event_id] = event

            if self._config.threat_auto_quarantine and confidence >= 0.8:
                if self._sandbox:
                    self._sandbox.quarantine_peer(sender_id, reason="; ".join(reasons))
                event.status = ThreatStatus.QUARANTINED
                event.action_taken = "peer_quarantined"

            if self._trust_engine and confidence > 0:
                penalty = -confidence * self._config.threat_reputation_penalty
                self._trust_engine.update_trust_score(
                    sender_id, penalty,
                    reason=f"threat_detected: {'; '.join(reasons)}",
                    severity=event_type,
                )
                event.action_taken = f"trust_penalty_applied ({penalty:.2f})"

        log.info("Threat analysis for %s: confidence=%.2f, status=%s, reasons=%s",
                 sender_id, confidence, event.status.value, reasons)
        return event

    def _check_rate_anomaly(self, sender_id: str, message_type: str, payload: Dict) -> Tuple[float, str]:
        return 0.0, "rate_ok"

    def _check_payload_anomaly(self, sender_id: str, message_type: str, payload: Dict) -> Tuple[float, str]:
        suspicious_keys = ["exec", "eval", "__import__", "system", "popen", "subprocess",
                          "rm -rf", "DROP TABLE", "DELETE FROM", "<script>", "javascript:"]
        for key, value in self._flatten_payload(payload):
            for pattern in suspicious_keys:
                if isinstance(value, str) and pattern in value.lower():
                    return 0.6, f"suspicious_payload: key={key} matched={pattern}"
                if isinstance(key, str) and pattern in key.lower():
                    return 0.5, f"suspicious_key: key={key} matched={pattern}"
        return 0.0, "payload_ok"

    def _check_trust_anomaly(self, sender_id: str, message_type: str, payload: Dict) -> Tuple[float, str]:
        if self._trust_engine:
            score = self._trust_engine.get_trust_score(sender_id)
            if score < 0.2:
                return 0.7, f"low_trust_score: {score:.2f}"
            if score < 0.4:
                return 0.3, f"below_average_trust: {score:.2f}"
        return 0.0, "trust_ok"

    def _check_reputation(self, sender_id: str, message_type: str, payload: Dict) -> Tuple[float, str]:
        with self._lock:
            for indicator in self._indicators.values():
                if indicator.source == sender_id and indicator.is_active():
                    return 0.5, f"known_threat_indicator: {indicator.indicator_type.value}"
        return 0.0, "reputation_ok"

    def report_threat_indicator(
        self, source: str, indicator_type: IndicatorType,
        value: str, confidence: float, expires_in: int = 86400,
    ) -> ThreatIndicator:
        indicator = ThreatIndicator(
            indicator_id=f"ind-{source}-{int(time.time())}",
            source=source,
            indicator_type=indicator_type,
            value=value,
            confidence=confidence,
            first_seen=time.time(),
            last_seen=time.time(),
            expires_at=time.time() + expires_in,
        )
        with self._lock:
            self._indicators[indicator.indicator_id] = indicator
        log.info("Threat indicator registered: %s from %s (conf=%.2f)", value[:40], source, confidence)
        return indicator

    def get_events(self, status: Optional[ThreatStatus] = None) -> List[ThreatEvent]:
        with self._lock:
            events = list(self._threats.values())
            if status:
                events = [e for e in events if e.status == status]
            return sorted(events, key=lambda e: e.timestamp, reverse=True)

    def get_indicators(self) -> List[ThreatIndicator]:
        with self._lock:
            return list(self._indicators.values())

    def resolve_threat(self, event_id: str, resolution: str = "") -> bool:
        with self._lock:
            event = self._threats.get(event_id)
            if event:
                event.status = ThreatStatus.RESOLVED
                event.action_taken = resolution or "manually_resolved"
                return True
            return False

    def cleanup_expired(self) -> int:
        removed = 0
        with self._lock:
            expired = [eid for eid, e in self._threats.items() if e.is_expired()]
            for eid in expired:
                del self._threats[eid]
                removed += 1
            expired_ind = [iid for iid, i in self._indicators.items() if i.is_expired()]
            for iid in expired_ind:
                del self._indicators[iid]
                removed += 1
        return removed

    def get_statistics(self) -> dict:
        with self._lock:
            return {
                "total_threats": len(self._threats),
                "active_threats": sum(1 for e in self._threats.values() if e.status in (ThreatStatus.DETECTED, ThreatStatus.QUARANTINED)),
                "resolved_threats": sum(1 for e in self._threats.values() if e.status == ThreatStatus.RESOLVED),
                "indicators": len(self._indicators),
                "auto_quarantine": self._config.threat_auto_quarantine,
                "confidence_threshold": self._config.threat_confidence_threshold,
            }

    def _flatten_payload(self, d: Any, parent_key: str = "") -> List[Tuple[str, Any]]:
        items: List[Tuple[str, Any]] = []
        if isinstance(d, dict):
            for k, v in d.items():
                new_key = f"{parent_key}.{k}" if parent_key else str(k)
                items.extend(self._flatten_payload(v, new_key))
        elif isinstance(d, list):
            for i, v in enumerate(d):
                new_key = f"{parent_key}[{i}]"
                items.extend(self._flatten_payload(v, new_key))
        else:
            items.append((parent_key, d))
        return items

    def export_state(self) -> dict:
        with self._lock:
            return {
                "threats": {k: v.to_dict() for k, v in self._threats.items()},
                "indicators": {k: v.to_dict() for k, v in self._indicators.items()},
            }

    def import_state(self, data: dict):
        for eid, edata in data.get("threats", {}).items():
            with self._lock:
                self._threats[eid] = ThreatEvent(**edata)
        for iid, idata in data.get("indicators", {}).items():
            with self._lock:
                self._indicators[iid] = ThreatIndicator(**idata)
