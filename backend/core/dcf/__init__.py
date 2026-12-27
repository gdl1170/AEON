from core.dcf.artifact_serializer import deserialize_artifact, serialize_artifact
from core.dcf.artifact_validator import validate_artifact
from core.dcf.config import DCFConfig
from core.dcf.distributed_cognition_engine import DistributedCognitionEngine
from core.dcf.distributed_configuration import DistributedConfiguration
from core.dcf.distributed_event_bus import DistributedEventBus
from core.dcf.distributed_metrics import DistributedMetrics
from core.dcf.distributed_sync_scheduler import DistributedSyncScheduler
from core.dcf.knowledge_exchange_engine import KnowledgeExchangeEngine
from core.dcf.models import (
    ArtifactStatus,
    ArtifactType,
    CognitiveArtifact,
    DCFMessage,
    DCFMetricsSnapshot,
    MessageType,
    PeerConnection,
    PeerInfo,
    PeerStatus,
    SyncState,
    TrustRecord,
)
from core.dcf.network_manager import NetworkManager
from core.dcf.network_security import AccessController, NonceManager, RateLimiter
from core.dcf.peer_discovery import PeerDiscovery
from core.dcf.peer_registry import PeerRegistry
from core.dcf.persistence import (
    load_artifact_history,
    load_peer_registry,
    load_trust_data,
    save_artifact_history,
    save_dcf_statistics,
    save_peer_registry,
    save_trust_data,
)
from core.dcf.remote_state_manager import RemoteStateManager
from core.dcf.security import sign_message, verify_message
from core.dcf.trust_engine import TrustEngine


def create_dcf_engine(
    aeon_id: str,
    config: DCFConfig,
    event_bus=None,
    knowledge_graph=None,
    memory=None,
    self_model=None,
    truth_engine=None,
    genome=None,
) -> DistributedCognitionEngine:
    engine = DistributedCognitionEngine(
        aeon_id=aeon_id,
        config=config,
        event_bus=event_bus,
        knowledge_graph=knowledge_graph,
        memory=memory,
        self_model=self_model,
        truth_engine=truth_engine,
        genome=genome,
    )
    return engine

__all__ = [
    "DistributedCognitionEngine",
    "DCFConfig",
    "CognitiveArtifact", "ArtifactType", "ArtifactStatus",
    "PeerInfo", "PeerStatus", "PeerConnection", "TrustRecord",
    "DCFMessage", "MessageType", "SyncState", "DCFMetricsSnapshot",
    "PeerRegistry", "PeerDiscovery", "TrustEngine", "NetworkManager",
    "KnowledgeExchangeEngine", "DistributedEventBus", "DistributedSyncScheduler",
    "DistributedMetrics", "DistributedConfiguration",
    "RemoteStateManager", "RateLimiter", "AccessController", "NonceManager",
    "serialize_artifact", "deserialize_artifact", "validate_artifact",
    "sign_message", "verify_message",
    "save_peer_registry", "load_peer_registry",
    "save_trust_data", "load_trust_data",
    "save_artifact_history", "load_artifact_history",
    "save_dcf_statistics",
    "create_dcf_engine",
]
