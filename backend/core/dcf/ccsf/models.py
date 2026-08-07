from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ThreatSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class ArtifactSecurityStatus(str, Enum):
    PENDING = "pending"
    HASH_VERIFIED = "hash_verified"
    SIGNATURE_VALIDATED = "signature_validated"
    SENDER_AUTHENTICATED = "sender_authenticated"
    VERSION_VALIDATED = "version_validated"
    ONTOLOGY_VALIDATED = "ontology_validated"
    SEMANTIC_VALIDATED = "semantic_validated"
    TRUST_EVALUATED = "trust_evaluated"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    QUARANTINED = "quarantined"
    SANDBOXED = "sandboxed"


class CertificateStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
    SUSPENDED = "suspended"
    PENDING = "pending"


class SandboxStatus(str, Enum):
    PENDING = "pending"
    RELEASED = "released"
    QUARANTINED = "quarantined"
    EXPIRED = "expired"
    UNSANDBOXED = "unsandboxed"


class ThreatStatus(str, Enum):
    DETECTED = "detected"
    QUARANTINED = "quarantined"
    RESOLVED = "resolved"
    CLEARED = "cleared"
    MONITORING = "monitoring"


class IntrusionSeverity(str, Enum):
    ALERT = "alert"
    SUSPICIOUS = "suspicious"
    MONITORING = "monitoring"


class IntrusionStatus(str, Enum):
    ALERT = "alert"
    SUSPICIOUS = "suspicious"
    MONITORING = "monitoring"


class AnomalyScore(str, Enum):
    MESSAGE_RATE = "message_rate"
    ARTIFACT_RATE = "artifact_rate"
    BEHAVIORAL_DEVIATION = "behavioral_deviation"
    TRUST_CORRELATION = "trust_correlation"


class IndicatorType(str, Enum):
    IP_ADDRESS = "ip_address"
    DOMAIN = "domain"
    HASH = "hash"
    CERTIFICATE = "certificate"
    PEER_ID = "peer_id"
    BEHAVIORAL = "behavioral"


class AuditEventType(str, Enum):
    ARTIFACT_RECEIVED = "artifact.received"
    ARTIFACT_VERIFIED = "artifact.verified"
    ARTIFACT_REJECTED = "artifact.rejected"
    ARTIFACT_ACCEPTED = "artifact.accepted"
    ARTIFACT_SANDBOXED = "artifact.sandboxed"
    ARTIFACT_PROMOTED = "artifact.promoted"
    MESSAGE_RECEIVED = "message.received"
    PEER_AUTHENTICATED = "peer.authenticated"
    PEER_FAILED = "peer.authentication_failed"
    PEER_SANDBOXED = "peer.sandboxed"
    THREAT_DETECTED = "threat.detected"
    THREAT_REPORTED = "threat.reported"
    IDS_ALERT = "ids.alert"
    REPLAY_DETECTED = "replay.detected"
    CERTIFICATE_ROTATED = "certificate.rotated"
    CERTIFICATE_REVOKED = "certificate.revoked"
    KEY_ROTATED = "key.rotated"
    POLICY_UPDATED = "policy.updated"
    TRUST_UPDATED = "trust.updated"
    CONTRADICTION_DETECTED = "contradiction.detected"
    ANOMALY_DETECTED = "anomaly.detected"
    SANDBOX_DECISION = "sandbox.decision"
    ESCALATION = "escalation"


# ── Core Data Classes ───────────────────────────────────────────


@dataclass
class CCSFIdentity:
    aeon_id: str
    public_key: str
    private_key: str
    certificate: str
    certificate_fingerprint: str
    protocol_version: str = "1.0"
    created_at: float = field(default_factory=time.time)
    last_rotation: float = field(default_factory=time.time)
    rotation_history: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aeon_id": self.aeon_id,
            "public_key": self.public_key,
            "certificate_fingerprint": self.certificate_fingerprint,
            "protocol_version": self.protocol_version,
            "created_at": self.created_at,
            "last_rotation": self.last_rotation,
            "rotation_count": len(self.rotation_history),
        }

    def to_secure_dict(self) -> Dict[str, Any]:
        return {
            **self.to_dict(),
            "private_key": self.private_key,
            "certificate": self.certificate,
            "rotation_history": self.rotation_history[-10:],
        }


@dataclass
class PeerCertificate:
    aeon_id: str
    public_key: str
    certificate: str
    fingerprint: str
    issuer: str
    status: CertificateStatus = CertificateStatus.PENDING
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0
    revoked_at: float = 0.0
    revocation_reason: str = ""
    signed_by: str = ""

    def is_expired(self) -> bool:
        return self.expires_at > 0 and time.time() > self.expires_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aeon_id": self.aeon_id,
            "fingerprint": self.fingerprint,
            "issuer": self.issuer,
            "status": self.status.value if hasattr(self.status, "value") else self.status,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "revoked_at": self.revoked_at,
            "revocation_reason": self.revocation_reason,
            "signed_by": self.signed_by,
        }


@dataclass
class SecurityArtifact:
    artifact_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    sender_id: str = ""
    timestamp: float = field(default_factory=time.time)
    version: str = "1.0"
    hash: str = ""
    signature: str = ""
    nonce: str = ""
    ontology_version: str = ""
    confidence_score: float = 0.0
    payload: Dict[str, Any] = field(default_factory=dict)
    status: ArtifactSecurityStatus = ArtifactSecurityStatus.PENDING
    verified_by: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "sender_id": self.sender_id,
            "timestamp": self.timestamp,
            "version": self.version,
            "hash": self.hash,
            "signature": self.signature,
            "nonce": self.nonce,
            "ontology_version": self.ontology_version,
            "confidence_score": self.confidence_score,
            "status": self.status.value if hasattr(self.status, "value") else self.status,
            "verified_by": self.verified_by,
        }


@dataclass
class ThreatEvent:
    event_id: str
    source: str
    threat_type: str
    severity: ThreatSeverity
    confidence: float
    details: Dict[str, Any]
    indicators: List[str]
    timestamp: float
    status: ThreatStatus = ThreatStatus.DETECTED
    action_taken: str = ""

    def is_expired(self, max_age: float = 86400) -> bool:
        return time.time() - self.timestamp > max_age

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "source": self.source,
            "threat_type": self.threat_type,
            "severity": self.severity.value if hasattr(self.severity, "value") else self.severity,
            "confidence": self.confidence,
            "details": self.details,
            "indicators": self.indicators,
            "timestamp": self.timestamp,
            "status": self.status.value if hasattr(self.status, "value") else self.status,
            "action_taken": self.action_taken,
        }


@dataclass
class ThreatIndicator:
    indicator_id: str
    source: str
    indicator_type: IndicatorType
    value: str
    confidence: float
    first_seen: float
    last_seen: float
    expires_at: float

    def is_active(self) -> bool:
        return time.time() < self.expires_at

    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "indicator_id": self.indicator_id,
            "source": self.source,
            "indicator_type": self.indicator_type.value if hasattr(self.indicator_type, "value") else self.indicator_type,
            "value": self.value,
            "confidence": self.confidence,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "expires_at": self.expires_at,
            "active": self.is_active(),
        }


@dataclass
class IntrusionEvent:
    event_id: str
    source: str
    message_count: int
    message_rate: float
    artifact_rate: float
    anomaly_scores: List[AnomalyScore]
    confidence: float
    timestamp: float
    status: IntrusionStatus = IntrusionStatus.MONITORING
    action_taken: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "source": self.source,
            "message_count": self.message_count,
            "message_rate": self.message_rate,
            "artifact_rate": self.artifact_rate,
            "anomaly_scores": [s.value if hasattr(s, "value") else s for s in self.anomaly_scores],
            "confidence": self.confidence,
            "timestamp": self.timestamp,
            "status": self.status.value if hasattr(self.status, "value") else self.status,
            "action_taken": self.action_taken,
        }


@dataclass
class TrustEvaluation:
    peer_id: str
    score: float
    previous_score: float
    delta: float
    reason: str
    severity: ThreatSeverity
    timestamp: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "peer_id": self.peer_id,
            "score": self.score,
            "previous_score": self.previous_score,
            "delta": self.delta,
            "reason": self.reason,
            "severity": self.severity.value if hasattr(self.severity, "value") else self.severity,
            "timestamp": self.timestamp,
        }


@dataclass
class SandboxEntry:
    aeon_id: str
    status: SandboxStatus = SandboxStatus.PENDING
    reason: str = ""
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0
    validations_received: int = 0
    tests_passed: int = 0
    minimum_validations: int = 2
    minimum_tests: int = 3

    def is_expired(self) -> bool:
        return self.expires_at > 0 and time.time() > self.expires_at

    def can_exit(self) -> bool:
        return (self.validations_received >= self.minimum_validations and
                self.tests_passed >= self.minimum_tests)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aeon_id": self.aeon_id,
            "status": self.status.value if hasattr(self.status, "value") else self.status,
            "reason": self.reason,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "validations_received": self.validations_received,
            "tests_passed": self.tests_passed,
            "minimum_validations": self.minimum_validations,
            "minimum_tests": self.minimum_tests,
        }


@dataclass
class AuditEntry:
    event_type: AuditEventType
    source: str
    target: str = ""
    severity: str = "INFO"
    details: Dict[str, Any] = field(default_factory=dict)
    peer_id: str = ""
    aeon_id: str = ""
    timestamp: float = field(default_factory=time.time)
    entry_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    hash: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "event_type": self.event_type.value if hasattr(self.event_type, "value") else self.event_type,
            "source": self.source,
            "target": self.target,
            "severity": self.severity,
            "peer_id": self.peer_id,
            "timestamp": self.timestamp,
            "hash": self.hash[:16] if self.hash else "",
        }


@dataclass
class ReputationRecord:
    peer_id: str
    knowledge_accuracy: float = 0.5
    prediction_accuracy: float = 0.5
    historical_reliability: float = 0.5
    false_information_rate: float = 0.0
    contradiction_rate: float = 0.0
    trust_score: float = 0.5
    interactions: int = 0
    last_updated: float = field(default_factory=time.time)
    security_incidents: int = 0
    network_behavior_score: float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
