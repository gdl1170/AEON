from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set


class PeerStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    UNREACHABLE = "unreachable"
    SUSPENDED = "suspended"
    UNKNOWN = "unknown"


class MessageType(str, Enum):
    DISCOVERY_REQUEST = "dcf.discovery.request"
    DISCOVERY_RESPONSE = "dcf.discovery.response"
    HANDSHAKE = "dcf.handshake"
    HANDSHAKE_RESPONSE = "dcf.handshake.response"
    HEARTBEAT = "dcf.heartbeat"
    HEARTBEAT_RESPONSE = "dcf.heartbeat.response"
    ARTIFACT_SHARE = "dcf.artifact.share"
    ARTIFACT_REQUEST = "dcf.artifact.request"
    ARTIFACT_RESPONSE = "dcf.artifact.response"
    ARTIFACT_ACK = "dcf.artifact.ack"
    ARTIFACT_REJECT = "dcf.artifact.reject"
    KNOWLEDGE_PUSH = "dcf.knowledge.push"
    KNOWLEDGE_PULL_REQUEST = "dcf.knowledge.pull.request"
    KNOWLEDGE_RESPONSE = "dcf.knowledge.response"
    SYNC_REQUEST = "dcf.sync.request"
    SYNC_RESPONSE = "dcf.sync.response"
    TRUST_UPDATE = "dcf.trust.update"
    PEER_INFO = "dcf.peer.info"
    PEER_INFO_RESPONSE = "dcf.peer.info.response"
    ERROR = "dcf.error"
    CAPABILITY_SHARE = "dcf.capability.share"
    STRATEGY_SHARE = "dcf.strategy.share"
    EVOLUTION_SHARE = "dcf.evolution.share"


class ArtifactType(str, Enum):
    KNOWLEDGE = "knowledge"
    EXPERIENCE = "experience"
    STRATEGY = "strategy"
    HYPOTHESIS = "hypothesis"
    BELIEF = "belief"
    CONCEPT = "concept"
    REASONING = "reasoning"
    SIMULATION = "simulation"
    CAPABILITY_DELTA = "capability_delta"
    EVOLUTION = "evolution"
    GOAL = "goal"
    PREDICTION = "prediction"
    CAUSAL = "causal"
    REFLECTION = "reflection"
    LEARNING = "learning"


class ArtifactStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    ANALYZED = "analyzed"
    INTEGRATED = "integrated"
    EXPIRED = "expired"


@dataclass
class PeerInfo:
    aeon_id: str
    hostname: str
    ip_address: str
    port: int
    version: str = "1.0.0"
    protocol_version: str = "1.0"
    capabilities: Dict[str, float] = field(default_factory=dict)
    cognitive_level: float = 0.0
    maturity: float = 0.0
    status: PeerStatus = PeerStatus.UNKNOWN
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    latency: float = 0.0
    trust_score: float = 0.5
    discovery_method: str = "manual"
    tags: Set[str] = field(default_factory=set)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aeon_id": self.aeon_id,
            "hostname": self.hostname,
            "ip_address": self.ip_address,
            "port": self.port,
            "version": self.version,
            "protocol_version": self.protocol_version,
            "capabilities": self.capabilities,
            "cognitive_level": self.cognitive_level,
            "maturity": self.maturity,
            "status": self.status.value,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "latency": self.latency,
            "trust_score": self.trust_score,
            "discovery_method": self.discovery_method,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PeerInfo:
        return cls(
            aeon_id=data["aeon_id"],
            hostname=data.get("hostname", ""),
            ip_address=data.get("ip_address", ""),
            port=data.get("port", 9100),
            version=data.get("version", "1.0.0"),
            protocol_version=data.get("protocol_version", "1.0"),
            capabilities=data.get("capabilities", {}),
            cognitive_level=data.get("cognitive_level", 0.0),
            maturity=data.get("maturity", 0.0),
            status=PeerStatus(data.get("status", PeerStatus.UNKNOWN.value)),
            first_seen=data.get("first_seen", time.time()),
            last_seen=data.get("last_seen", time.time()),
            latency=data.get("latency", 0.0),
            trust_score=data.get("trust_score", 0.5),
            discovery_method=data.get("discovery_method", "manual"),
            tags=set(data.get("tags", [])),
        )


@dataclass
class PeerConnection:
    peer_id: str
    url: str
    connected_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    messages_sent: int = 0
    messages_received: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    errors: int = 0


@dataclass
class CognitiveArtifact:
    artifact_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    artifact_type: ArtifactType = ArtifactType.KNOWLEDGE
    source_id: str = ""
    target_id: str = ""
    domain: str = "general"
    data: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5
    trust_weight: float = 1.0
    version: int = 1
    created_at: float = field(default_factory=time.time)
    ttl: int = 86400
    signature: str = ""
    parent_id: Optional[str] = None
    correlation_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_expired(self) -> bool:
        return time.time() > (self.created_at + self.ttl)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "artifact_type": self.artifact_type.value,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "domain": self.domain,
            "data": self.data,
            "confidence": self.confidence,
            "trust_weight": self.trust_weight,
            "version": self.version,
            "created_at": self.created_at,
            "ttl": self.ttl,
            "signature": self.signature,
            "parent_id": self.parent_id,
            "correlation_id": self.correlation_id,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CognitiveArtifact:
        return cls(
            artifact_id=data.get("artifact_id", str(uuid.uuid4())),
            artifact_type=ArtifactType(data.get("artifact_type", "knowledge")),
            source_id=data.get("source_id", ""),
            target_id=data.get("target_id", ""),
            domain=data.get("domain", "general"),
            data=data.get("data", {}),
            confidence=data.get("confidence", 0.5),
            trust_weight=data.get("trust_weight", 1.0),
            version=data.get("version", 1),
            created_at=data.get("created_at", time.time()),
            ttl=data.get("ttl", 86400),
            signature=data.get("signature", ""),
            parent_id=data.get("parent_id"),
            correlation_id=data.get("correlation_id"),
            metadata=data.get("metadata", {}),
        )


@dataclass
class DCFMessage:
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    message_type: MessageType = MessageType.HEARTBEAT
    source_id: str = ""
    target_id: str = ""
    version: str = "1.0"
    timestamp: float = field(default_factory=time.time)
    payload: Dict[str, Any] = field(default_factory=dict)
    artifacts: List[CognitiveArtifact] = field(default_factory=list)
    signature: str = ""
    ttl: int = 60
    correlation_id: Optional[str] = None
    reply_to: Optional[str] = None

    def is_expired(self) -> bool:
        return time.time() > (self.timestamp + self.ttl)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "message_type": self.message_type.value,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "version": self.version,
            "timestamp": self.timestamp,
            "payload": self.payload,
            "artifacts": [a.to_dict() for a in self.artifacts],
            "signature": self.signature,
            "ttl": self.ttl,
            "correlation_id": self.correlation_id,
            "reply_to": self.reply_to,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DCFMessage:
        artifacts = [
            CognitiveArtifact.from_dict(a) if isinstance(a, dict) else a
            for a in data.get("artifacts", [])
        ]
        return cls(
            message_id=data.get("message_id", str(uuid.uuid4())),
            message_type=MessageType(data.get("message_type", "dcf.heartbeat")),
            source_id=data.get("source_id", ""),
            target_id=data.get("target_id", ""),
            version=data.get("version", "1.0"),
            timestamp=data.get("timestamp", time.time()),
            payload=data.get("payload", {}),
            artifacts=artifacts,
            signature=data.get("signature", ""),
            ttl=data.get("ttl", 60),
            correlation_id=data.get("correlation_id"),
            reply_to=data.get("reply_to"),
        )

    def to_json(self) -> str:
        import json
        return json.dumps(self.to_dict(), default=str)


@dataclass
class TrustRecord:
    peer_id: str
    score: float = 0.5
    historical_accuracy: float = 0.5
    knowledge_quality: float = 0.5
    coherence_score: float = 0.5
    stability_score: float = 0.5
    error_rate: float = 0.0
    latency_score: float = 1.0
    reputation: float = 0.5
    interactions: int = 0
    last_updated: float = field(default_factory=time.time)
    history: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "peer_id": self.peer_id,
            "score": self.score,
            "historical_accuracy": self.historical_accuracy,
            "knowledge_quality": self.knowledge_quality,
            "coherence_score": self.coherence_score,
            "stability_score": self.stability_score,
            "error_rate": self.error_rate,
            "latency_score": self.latency_score,
            "reputation": self.reputation,
            "interactions": self.interactions,
            "last_updated": self.last_updated,
            "history": self.history[-100:],
        }


@dataclass
class DCFMetricsSnapshot:
    timestamp: float = field(default_factory=time.time)
    peers_online: int = 0
    peers_total: int = 0
    artifacts_shared: int = 0
    artifacts_accepted: int = 0
    artifacts_rejected: int = 0
    messages_sent: int = 0
    messages_received: int = 0
    syncs_completed: int = 0
    syncs_failed: int = 0
    trust_updates: int = 0
    errors_total: int = 0
    avg_latency: float = 0.0
    avg_trust: float = 0.5
    bandwidth_used: int = 0
    uptime: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()}


@dataclass
class SyncState:
    peer_id: str
    last_sync: float = 0.0
    last_artifact_id: str = ""
    artifacts_synced: int = 0
    in_progress: bool = False
    errors: int = 0
    status: str = "idle"
