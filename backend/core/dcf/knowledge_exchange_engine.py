from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core.dcf.models import (
    ArtifactStatus,
    ArtifactType,
    CognitiveArtifact,
    PeerInfo,
    PeerStatus,
)
from core.dcf.artifact_validator import validate_artifact

log = logging.getLogger("aeon.dcf.knowledge_exchange")


ExchangeResult = Tuple[bool, str]


class KnowledgeExchangeEngine:
    def __init__(self, config: object, registry: object, trust_engine: object, network_manager: object):
        self._config = config
        self._registry = registry
        self._trust = trust_engine
        self._network = network_manager
        self._received_artifacts: Dict[str, CognitiveArtifact] = {}
        self._accepted_artifacts: Dict[str, CognitiveArtifact] = {}
        self._rejected_artifacts: Dict[str, CognitiveArtifact] = {}
        self._subscriptions: Dict[str, List[Callable]] = {}
        self._domain_subscriptions: Dict[str, List[Callable]] = {}
        self._lock = Lock()
        self._stats = {"shared": 0, "received": 0, "accepted": 0, "rejected": 0, "pushed": 0, "pulled": 0}

    async def share_artifact(
        self,
        artifact: CognitiveArtifact,
        target_peers: Optional[List[PeerInfo]] = None,
    ) -> ExchangeResult:
        valid, errors = validate_artifact(artifact, self._config)
        if not valid:
            return False, f"Validation failed: {'; '.join(errors)}"

        artifact.trust_weight = self._trust.weight_artifact(artifact)

        if target_peers is None:
            target_peers = self._registry.get_online_peers()

        if not target_peers:
            return False, "No online peers to share with"

        success, failed = await self._network.broadcast_artifact(target_peers, artifact)
        with self._lock:
            self._stats["shared"] += 1
        self._notify_subscribers("artifact_shared", artifact)
        return True, f"Shared with {success} peers ({failed} failed)"

    async def push_knowledge(
        self,
        peer: PeerInfo,
        artifacts: List[CognitiveArtifact],
    ) -> ExchangeResult:
        valid_artifacts = []
        for a in artifacts:
            v, _ = validate_artifact(a, self._config)
            if v:
                a.trust_weight = self._trust.weight_artifact(a)
                valid_artifacts.append(a)

        if not valid_artifacts:
            return False, "No valid artifacts to push"

        success = 0
        for artifact in valid_artifacts:
            if await self._network.send_artifact(peer, artifact):
                success += 1

        with self._lock:
            self._stats["pushed"] += success
        return True, f"Pushed {success}/{len(valid_artifacts)} artifacts to {peer.aeon_id}"

    async def pull_knowledge(
        self,
        peer: PeerInfo,
        artifact_types: Optional[List[str]] = None,
        domain: Optional[str] = None,
        limit: int = 50,
    ) -> List[CognitiveArtifact]:
        artifacts = await self._network.request_artifacts(peer, artifact_types, domain)
        accepted = []
        for artifact in artifacts:
            result = self.receive_artifact(artifact)
            if result:
                accepted.append(artifact)
        with self._lock:
            self._stats["pulled"] += len(accepted)
        return accepted

    def receive_artifact(
        self,
        artifact: CognitiveArtifact,
        auto_accept_threshold: float = 0.3,
    ) -> bool:
        valid, errors = validate_artifact(artifact, self._config)
        if not valid:
            log.debug("Rejected invalid artifact %s: %s", artifact.artifact_id, errors)
            self._store_rejected(artifact, errors)
            return False

        weighted_confidence = self._trust.weight_artifact(artifact)

        with self._lock:
            self._received_artifacts[artifact.artifact_id] = artifact
            self._stats["received"] += 1

        if weighted_confidence >= auto_accept_threshold:
            self._accept_artifact(artifact, weighted_confidence)
            return True
        else:
            self._store_rejected(artifact, ["Trust-weighted confidence below threshold"])
            return False

    def accept_artifact(self, artifact_id: str) -> bool:
        with self._lock:
            if artifact_id in self._received_artifacts:
                artifact = self._received_artifacts.pop(artifact_id)
                self._accepted_artifacts[artifact_id] = artifact
                self._stats["accepted"] += 1
                self._update_trust_on_accept(artifact)
                self._notify_subscribers("artifact_accepted", artifact)
                return True
            return False

    def reject_artifact(self, artifact_id: str) -> bool:
        with self._lock:
            if artifact_id in self._received_artifacts:
                artifact = self._received_artifacts.pop(artifact_id)
                self._rejected_artifacts[artifact_id] = artifact
                self._stats["rejected"] += 1
                self._update_trust_on_reject(artifact)
                self._notify_subscribers("artifact_rejected", artifact)
                return True
            return False

    def get_accepted_artifacts(
        self, artifact_type: Optional[ArtifactType] = None, domain: Optional[str] = None
    ) -> List[CognitiveArtifact]:
        with self._lock:
            results = list(self._accepted_artifacts.values())
        if artifact_type:
            results = [a for a in results if a.artifact_type == artifact_type]
        if domain:
            results = [a for a in results if a.domain == domain]
        return sorted(results, key=lambda a: a.created_at, reverse=True)

    def get_received_artifacts(
        self, status: Optional[ArtifactStatus] = None
    ) -> List[CognitiveArtifact]:
        with self._lock:
            if status == ArtifactStatus.ACCEPTED:
                return list(self._accepted_artifacts.values())
            elif status == ArtifactStatus.REJECTED:
                return list(self._rejected_artifacts.values())
            return list(self._received_artifacts.values())

    def get_artifacts_by_peer(self, peer_id: str) -> List[CognitiveArtifact]:
        with self._lock:
            return [
                a for a in self._accepted_artifacts.values()
                if a.source_id == peer_id
            ]

    def on_artifact(self, event: str, callback: Callable):
        self._subscriptions.setdefault(event, []).append(callback)

    def on_domain(self, domain: str, callback: Callable):
        self._domain_subscriptions.setdefault(domain, []).append(callback)

    def _accept_artifact(self, artifact: CognitiveArtifact, weighted_confidence: float):
        with self._lock:
            self._accepted_artifacts[artifact.artifact_id] = artifact
            self._stats["accepted"] += 1
        self._update_trust_on_accept(artifact)
        self._notify_subscribers("artifact_accepted", artifact)

    def _store_rejected(self, artifact: CognitiveArtifact, reasons: List[str]):
        with self._lock:
            artifact.metadata["rejection_reasons"] = reasons
            self._rejected_artifacts[artifact.artifact_id] = artifact
            self._stats["rejected"] += 1
        self._update_trust_on_reject(artifact)
        self._notify_subscribers("artifact_rejected", artifact)

    def _update_trust_on_accept(self, artifact: CognitiveArtifact):
        self._trust.update_from_artifact(artifact.source_id, artifact, accepted=True)

    def _update_trust_on_reject(self, artifact: CognitiveArtifact):
        self._trust.update_from_artifact(artifact.source_id, artifact, accepted=False)

    def _notify_subscribers(self, event: str, artifact: CognitiveArtifact):
        for cb in self._subscriptions.get(event, []):
            try:
                cb(artifact)
            except Exception:
                log.warning("Subscription handler error for %s", event, exc_info=True)
        for cb in self._domain_subscriptions.get(artifact.domain, []):
            try:
                cb(artifact)
            except Exception:
                log.warning("Domain subscription handler error", exc_info=True)

    def get_statistics(self) -> dict:
        with self._lock:
            return dict(self._stats)
