from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.dcf.ccsf.anti_replay import AntiReplayProtection
from core.dcf.ccsf.artifact_security import ArtifactSecurityPipeline
from core.dcf.ccsf.audit import AuditService
from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.identity import PKIManager
from core.dcf.ccsf.ids import IntrusionDetectionSystem
from core.dcf.ccsf.models import (
    ArtifactSecurityStatus,
    AuditEventType,
    CCSFIdentity,
    IntrusionEvent,
    IntrusionStatus,
    SandboxEntry,
    SecurityArtifact,
    ThreatEvent,
    ThreatStatus,
)
from core.dcf.ccsf.policy import PolicyEnforcer
from core.dcf.ccsf.sandbox import SecuritySandbox
from core.dcf.ccsf.signing import SigningService
from core.dcf.ccsf.threat import ThreatDetector
from core.dcf.ccsf.trust import TrustEngine
from core.state_artifacts import write_state_artifact

log = logging.getLogger("aeon.ccsf.engine")


class CognitiveSecurityEngine:
    def __init__(
        self, config: Optional[CCSFConfig] = None,
        dcf_engine=None, event_bus=None,
    ):
        self._config = config or CCSFConfig()
        self._dcf_engine = dcf_engine
        self._event_bus = event_bus
        self._running = False
        self._lock = Lock()
        self._subscribers: Dict[str, List[Callable]] = {}
        self._tasks: List[asyncio.Task] = []

        self.identity = PKIManager(self._config)
        self.signing = SigningService(self._config, self.identity)
        self.anti_replay = AntiReplayProtection(self._config)
        self.artifact_pipeline = ArtifactSecurityPipeline(self._config, self.signing, self.identity)
        self.trust = TrustEngine(self._config)
        self.sandbox = SecuritySandbox(self._config)
        self.threat_detector = ThreatDetector(self._config, self.trust, self.sandbox)
        self.ids = IntrusionDetectionSystem(self._config, self.trust, self.sandbox)
        self.audit = AuditService(self._config)
        self.policy = PolicyEnforcer(self._config)

        os.makedirs(self._config.data_dir, exist_ok=True)

    def start(self):
        with self._lock:
            if self._running:
                return
            self._running = True
        self.policy.load_policies()
        log.info("CCSF Engine started (config: %s)", self._config.data_dir)

    def stop(self):
        with self._lock:
            if not self._running:
                return
            self._running = False
        self.save_state()
        log.info("CCSF Engine stopped")

    @property
    def running(self) -> bool:
        return self._running

    def initialize_identity(self, aeon_id: str) -> CCSFIdentity:
        return self.identity.generate_identity(aeon_id)

    def get_own_identity(self):
        return self.identity.get_identity()

    def process_incoming_artifact(
        self, artifact: SecurityArtifact,
        sender_public_key: str = "", sender_aeon_id: str = "",
    ) -> Tuple[ArtifactSecurityStatus, List[str]]:
        status, steps = self.artifact_pipeline.process_artifact(artifact, sender_public_key, sender_aeon_id)

        self.audit.log(
            AuditEventType.ARTIFACT_RECEIVED,
            source=sender_aeon_id or artifact.sender_id,
            target=self.get_own_identity().aeon_id if self.get_own_identity() else "",
            details={
                "artifact_id": artifact.artifact_id,
                "status": status.value,
                "steps": steps,
            },
        )
        return status, steps

    def analyze_security(self, sender_id: str, message_type: str, payload: Dict) -> ThreatEvent:
        threat = self.threat_detector.analyze_message(sender_id, message_type, payload)

        self.audit.log(
            AuditEventType.THREAT_DETECTED if threat.status != ThreatStatus.CLEARED else AuditEventType.MESSAGE_RECEIVED,
            source=sender_id,
            details={
                "threat_id": threat.event_id,
                "confidence": threat.confidence,
                "severity": threat.severity.value if hasattr(threat.severity, "value") else str(threat.severity),
                "indicators": threat.indicators,
            },
            severity=threat.severity.value if hasattr(threat.severity, "value") else "INFO",
        )
        return threat

    def monitor_traffic(self, sender_id: str, message_type: str = "", payload_size: int = 0) -> Optional[IntrusionEvent]:
        self.ids.record_message(sender_id, message_type, payload_size)
        event = self.ids.analyze_traffic(sender_id)
        if event:
            self.audit.log(
                AuditEventType.IDS_ALERT,
                source=sender_id,
                details={
                    "event_id": event.event_id,
                    "confidence": event.confidence,
                    "scores": [s.value for s in event.anomaly_scores],
                    "status": event.status.value if hasattr(event.status, "value") else str(event.status),
                },
                severity="HIGH" if event.status == IntrusionStatus.ALERT else "MEDIUM",
            )
        return event

    def evaluate_trust(self, peer_id: str, delta: float, reason: str = "") -> float:
        return self.trust.update_trust_score(peer_id, delta, reason=reason)

    def get_trust_score(self, peer_id: str) -> float:
        return self.trust.get_trust_score(peer_id)

    def sandbox_peer(self, aeon_id: str, reason: str = "") -> SandboxEntry:
        entry = self.sandbox.sandbox_peer(aeon_id, reason=reason)
        self.audit.log(
            AuditEventType.PEER_SANDBOXED,
            source=aeon_id,
            details={"reason": reason, "expires_at": entry.expires_at},
            severity="WARN",
        )
        return entry

    def check_message_replay(self, message_id: str, nonce: str, timestamp: float, sender_id: str) -> Tuple[bool, str]:
        ok, msg = self.anti_replay.check_message(message_id, nonce, timestamp, sender_id)
        if not ok:
            self.audit.log(
                AuditEventType.REPLAY_DETECTED,
                source=sender_id,
                details={"message_id": message_id, "reason": msg},
                severity="HIGH",
            )
        return ok, msg

    def sign_artifact(self, artifact: SecurityArtifact) -> SecurityArtifact:
        identity = self.identity.get_identity()
        if not identity:
            raise RuntimeError("No identity available for signing")
        signed = self.signing.sign_artifact(artifact, identity.private_key)
        log.info("Artifact signed: %s", artifact.artifact_id)
        return signed

    def subscribe(self, event_type: str, callback: Callable):
        with self._lock:
            self._subscribers.setdefault(event_type, []).append(callback)

    def _notify(self, event_type: str, data: Any):
        with self._lock:
            callbacks = list(self._subscribers.get(event_type, []))
        for cb in callbacks:
            try:
                cb(data)
            except Exception:
                log.exception("Subscriber error for %s", event_type)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "identity": {
                "has_identity": self.identity.get_identity() is not None,
                "peer_certificates": len(self.identity.get_all_certificates()),
            },
            "trust": self.trust.get_statistics(),
            "sandbox": self.sandbox.get_statistics(),
            "threat_detector": self.threat_detector.get_statistics(),
            "ids": self.ids.get_statistics(),
            "audit": self.audit.get_statistics(),
            "anti_replay": self.anti_replay.get_statistics(),
            "config": self._config.to_dict(),
        }

    def save_state(self, path: str = ""):
        filepath = path or os.path.join(self._config.data_dir, "ccsf_state.json")
        state = {
            "identity": self.identity.export_state(),
            "trust": self.trust.export_state(),
            "sandbox": self.sandbox.export_state(),
            "threat": self.threat_detector.export_state(),
            "ids": self.ids.export_state(),
            "audit": self.audit.export_state(),
            "policy": self.policy.export_state(),
            "saved_at": time.time(),
        }
        try:
            outcome = write_state_artifact(filepath, state, indent=2, artifact="ccsf_state.json")
            if not outcome.written:
                log.warning("CCSF state write refused: %s (%s)",
                            outcome.reason, outcome.path)
                return False
            log.info("CCSF state saved to %s", filepath)
        except Exception as exc:
            log.error("Failed to save CCSF state: %s", exc)

    def load_state(self, path: str = ""):
        filepath = path or os.path.join(self._config.data_dir, "ccsf_state.json")
        if not os.path.exists(filepath):
            log.info("No CCSF state file at %s", filepath)
            return
        try:
            with open(filepath) as f:
                state = json.load(f)
            self.identity.import_state(state.get("identity", {}))
            self.trust.import_state(state.get("trust", {}))
            self.sandbox.import_state(state.get("sandbox", {}))
            self.threat_detector.import_state(state.get("threat", {}))
            self.ids.import_state(state.get("ids", {}))
            self.audit.import_state(state.get("audit", {}))
            self.policy.import_state(state.get("policy", {}))
            log.info("CCSF state loaded from %s", filepath)
        except Exception as exc:
            log.error("Failed to load CCSF state: %s", exc)
