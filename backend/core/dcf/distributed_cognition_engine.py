from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Callable, List, Optional

from core.dcf.ccsf import CognitiveSecurityEngine, create_ccsf_engine
from core.dcf.ccsf.config import CCSFConfig
from core.dcf.config import DCFConfig
from core.dcf.distributed_event_bus import DistributedEventBus
from core.dcf.distributed_metrics import DistributedMetrics
from core.dcf.distributed_sync_scheduler import DistributedSyncScheduler
from core.dcf.knowledge_exchange_engine import KnowledgeExchangeEngine
from core.dcf.network_manager import NetworkManager
from core.dcf.network_security import AccessController, NonceManager, RateLimiter
from core.dcf.peer_discovery import PeerDiscovery
from core.dcf.peer_registry import PeerRegistry
from core.dcf.remote_state_manager import RemoteStateManager
from core.dcf.trust_engine import TrustEngine
from core.error_handling import log_silent_error
from core.state_artifacts import write_state_artifact

log = logging.getLogger("aeon.dcf.engine")


class DistributedCognitionEngine:
    def __init__(
        self,
        aeon_id: str,
        config: DCFConfig,
        event_bus=None,
        knowledge_graph=None,
        memory=None,
        self_model=None,
        truth_engine=None,
        genome=None,
    ):
        config.aeon_id = aeon_id or config.aeon_id
        self._aeon_id = config.aeon_id
        self._config = config

        self._event_bus = event_bus
        self._knowledge_graph = knowledge_graph
        self._memory = memory
        self._self_model = self_model
        self._truth_engine = truth_engine
        self._genome = genome

        os.makedirs(config.data_dir, exist_ok=True)

        self.rate_limiter = RateLimiter(
            max_requests=config.rate_limit_max,
            window=config.rate_limit_window,
        )
        self.access_controller = AccessController(config)
        self.nonce_manager = NonceManager()
        self.metrics = DistributedMetrics()
        self.peer_registry = PeerRegistry(config)
        self.trust_engine = TrustEngine(config)
        self.peer_discovery = PeerDiscovery(config, self.peer_registry)
        self.network_manager = NetworkManager(config, self.peer_registry, self.trust_engine)
        self.exchange_engine = KnowledgeExchangeEngine(
            config, self.peer_registry, self.trust_engine, self.network_manager,
        )
        self.remote_state_manager = RemoteStateManager(
            config, self.peer_registry, self.network_manager, self.trust_engine,
        )
        self.event_bus_dcf = DistributedEventBus(config, self.network_manager, self.peer_registry)
        self.sync_scheduler = DistributedSyncScheduler(
            config, self.peer_registry, self.network_manager, self.exchange_engine, self.event_bus_dcf,
        )

        ccsf_config = CCSFConfig.from_env()
        ccsf_config.data_dir = os.path.join(config.data_dir, "ccsf")
        self.ccsf: CognitiveSecurityEngine = create_ccsf_engine(
            ccsf_config, dcf_engine=self, event_bus=event_bus,
        )
        # Restore the CCSF identity/certificates/trust at boot (not only
        # after start): the security engine is the boot-time anchor for
        # message verification, so its state must be available early.
        self.ccsf.load_state()

        self._heartbeat_task: Optional[asyncio.Task] = None
        self._discovery_task: Optional[asyncio.Task] = None
        self._trust_decay_task: Optional[asyncio.Task] = None
        self._sync_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        self._monitoring_task: Optional[asyncio.Task] = None
        self._retry_task: Optional[asyncio.Task] = None

        self._running = False
        self._retry_queue: asyncio.Queue = asyncio.Queue()
        self._on_event: List[Callable] = []

        self._setup_internal_handlers()

    def _setup_internal_handlers(self):
        self.network_manager.on_message(self._handle_network_message)
        self.network_manager.set_artifact_receiver(self._receive_artifact)
        self.network_manager.set_artifact_provider(self._provide_artifacts)
        self.event_bus_dcf.on_dcf_event("*", self._bridge_dcf_event)

    def _receive_artifact(self, artifact):
        self.exchange_engine.receive_artifact(artifact)

    def _provide_artifacts(self, payload: dict) -> list:
        from core.dcf.models import ArtifactStatus
        types = [t for t in payload.get("artifact_types") or [] if t]
        domain = payload.get("domain") or ""
        limit = int(payload.get("limit") or 50)
        artifacts = self.exchange_engine.get_received_artifacts(ArtifactStatus.ACCEPTED)
        results = []
        for a in artifacts:
            if types and a.artifact_type.value not in types:
                continue
            if domain and a.domain != domain:
                continue
            results.append(a)
            if len(results) >= limit:
                break
        return results

    def _handle_network_message(self, message):
        reply = None
        try:
            if message.source_id and self.ccsf.running:
                ok, replay_msg = self.ccsf.check_message_replay(
                    getattr(message, "message_id", ""),
                    getattr(message, "nonce", ""),
                    getattr(message, "timestamp", 0.0),
                    message.source_id,
                )
                if not ok:
                    log.warning("CCSF anti-replay blocked message from %s: %s", message.source_id, replay_msg)
                    self.metrics.record_error()
                    return None

                threat = self.ccsf.analyze_security(
                    message.source_id,
                    getattr(message, "message_type", "unknown"),
                    getattr(message, "payload", {}),
                )
                if threat.confidence > self.ccsf.threat_detector._config.threat_confidence_threshold:
                    log.warning("CCSF threat blocked message from %s (conf=%.2f)", message.source_id, threat.confidence)
                    self.metrics.record_error()
                    return None

                self.ccsf.monitor_traffic(
                    message.source_id,
                    getattr(message, "message_type", "unknown"),
                    len(str(getattr(message, "payload", {}))),
                )

            reply = self.network_manager._process_message(message)
            self.event_bus_dcf.handle_peer_message(message)
            self.metrics.record_message_received()

            if message.message_type in ("dcf.heartbeat", "dcf.discovery.request", "dcf.peer.info"):
                if message.source_id:
                    self.peer_registry.update_status(message.source_id, "online")
        except Exception as exc:
            log.warning("Error handling network message: %s", exc)
            self.metrics.record_error()
        return reply

    def _bridge_dcf_event(self, event: dict):
        if self._event_bus:
            try:
                self._event_bus.publish(
                    event["type"],
                    event["data"],
                    source=event.get("source", "dcf"),
                )
            except Exception as exc:
                log_silent_error("distributed_cognition_engine", "internal", exc=exc)
        for cb in self._on_event:
            try:
                cb(event)
            except Exception as exc:
                log_silent_error("distributed_cognition_engine", "internal", exc=exc)

    async def start(self):
        if self._running:
            log.warning("DCF engine already running")
            return

        if not self._config.enabled:
            log.info("DCF is disabled, not starting engine")
            return

        self._running = True
        await self.network_manager.start()
        await self.sync_scheduler.start()

        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop(), name="dcf-heartbeat")
        self._discovery_task = asyncio.create_task(self._discovery_loop(), name="dcf-discovery")
        self._trust_decay_task = asyncio.create_task(self._trust_decay_loop(), name="dcf-trust-decay")
        self._sync_task = asyncio.create_task(self.sync_scheduler.periodic_sync(), name="dcf-sync")
        self._cleanup_task = asyncio.create_task(self._cleanup_loop(), name="dcf-cleanup")
        self._monitoring_task = asyncio.create_task(self._monitoring_loop(), name="dcf-monitoring")
        self._retry_task = asyncio.create_task(self._retry_loop(), name="dcf-retry")
        self._ccsf_task = asyncio.create_task(self._ccsf_loop(), name="dcf-ccsf")

        self.ccsf.start()
        if self.ccsf.running:
            log.info("CCSF engine started")

        log.info("DCF engine started (aeon_id=%s, %d peers known)",
                 self._aeon_id, len(self.peer_registry.get_all_peers()))

    async def stop(self):
        if not self._running:
            return

        self._running = False
        tasks = [
            self._heartbeat_task, self._discovery_task, self._trust_decay_task,
            self._sync_task, self._cleanup_task, self._monitoring_task, self._retry_task,
            self._ccsf_task,
        ]
        for t in tasks:
            if t and not t.done():
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass

        self.ccsf.stop()
        await self.sync_scheduler.stop()
        await self.network_manager.stop()
        log.info("DCF engine stopped")

    async def _heartbeat_loop(self):
        while self._running:
            await asyncio.sleep(self._config.heartbeat_interval)
            try:
                peers = self.peer_registry.get_all_peers()
                for peer in peers:
                    if peer.aeon_id == self._aeon_id:
                        continue
                    start = time.time()
                    ok = await self.network_manager.heartbeat(peer)
                    elapsed = time.time() - start
                    self.metrics.record_latency(elapsed)
                    if ok:
                        self.metrics.record_peer_online()
                    else:
                        # Producer for the retry queue: a peer that failed a
                        # heartbeat is retried by _retry_loop.
                        await self._retry_queue.put((peer.aeon_id, {"attempt": "heartbeat"}))
            except Exception as exc:
                log.warning("Heartbeat loop error: %s", exc)

    async def _discovery_loop(self):
        while self._running:
            await asyncio.sleep(self._config.discovery_interval)
            try:
                peers = self.peer_registry.get_all_peers()
                for peer in peers:
                    if peer.status.value != "online" and peer.aeon_id != self._aeon_id:
                        ok = await self.network_manager.heartbeat(peer)
                        if ok:
                            self.peer_registry.update_status(peer.aeon_id, "online")
                            self.metrics.record_peer_online()
            except Exception as exc:
                log.warning("Discovery loop error: %s", exc)

    async def _trust_decay_loop(self):
        while self._running:
            await asyncio.sleep(300.0)
            try:
                decays = self.trust_engine.apply_decay()
                if decays:
                    log.debug("Trust decay applied to %d peers", len(decays))
                    self.metrics.record_trust_scores(decays)
            except Exception as exc:
                log.warning("Trust decay loop error: %s", exc)

    async def _cleanup_loop(self):
        while self._running:
            await asyncio.sleep(self._config.cleanup_interval)
            try:
                removed = self.peer_registry.cleanup_stale()
                if removed:
                    log.info("Cleaned up %d stale peers", removed)
            except Exception as exc:
                log.warning("Cleanup loop error: %s", exc)

    async def _monitoring_loop(self):
        while self._running:
            await asyncio.sleep(15.0)
            try:
                peers = self.peer_registry.get_all_peers()
                online = sum(1 for p in peers if p.status.value == "online")
                total = len(peers)
                self.metrics.record_peer_online(online)
                self.metrics.record_peer_total(total)
            except Exception as exc:
                log.warning("Monitoring loop error: %s", exc)

    async def _retry_loop(self):
        while self._running:
            await asyncio.sleep(self._config.message_retry_delay)
            try:
                while not self._retry_queue.empty():
                    item = await self._retry_queue.get()
                    peer_id, _data = item
                    peer = self.peer_registry.get_peer(peer_id)
                    if peer:
                        log.info("Retrying message to %s", peer_id)
                        ok = await self.network_manager.heartbeat(peer)
                        if ok:
                            self.peer_registry.update_status(peer.aeon_id, "online")
                            self.metrics.record_peer_online()
            except Exception as exc:
                log.warning("Retry loop error: %s", exc)

    async def connect_peer(self, hostname: str, port: int, aeon_id: str = "") -> dict:
        info = self.peer_discovery.add_manual_peer(hostname, port, aeon_id)
        if not info:
            return {"success": False, "error": f"Cannot resolve {hostname}"}

        try:
            ok = await self.network_manager.heartbeat(info)
            if ok:
                self.event_bus_dcf.publish_dcf_event("peer.connected", {
                    "aeon_id": info.aeon_id,
                    "hostname": info.hostname,
                    "ip": info.ip_address,
                    "port": info.port,
                })
                return {
                    "success": True,
                    "peer": info.to_dict(),
                    "status": "connected",
                }
            else:
                return {
                    "success": False,
                    "peer": info.to_dict(),
                    "error": "Peer unreachable",
                }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    async def disconnect_peer(self, aeon_id: str) -> dict:
        peer = self.peer_registry.get_peer(aeon_id)
        if not peer:
            return {"success": False, "error": "Peer not found"}
        self.peer_registry.unregister(aeon_id)
        self.event_bus_dcf.publish_dcf_event("peer.disconnected", {
            "aeon_id": aeon_id,
        })
        return {"success": True, "message": f"Peer {aeon_id} disconnected"}

    async def share_artifact(self, artifact_data: dict, target_peers: Optional[List[str]] = None) -> dict:
        from core.dcf.models import CognitiveArtifact
        artifact = CognitiveArtifact.from_dict(artifact_data)
        artifact.source_id = self._aeon_id

        peers_to_share = None
        if target_peers:
            peers_to_share = [p for p in self.peer_registry.get_online_peers()
                              if p.aeon_id in target_peers]
        success, message = await self.exchange_engine.share_artifact(artifact, peers_to_share)
        if success:
            self.metrics.record_artifact_shared()
        return {"success": success, "message": message, "artifact_id": artifact.artifact_id}

    async def request_knowledge(self, peer_id: str, artifact_types: Optional[List[str]] = None,
                                 domain: Optional[str] = None) -> dict:
        peer = self.peer_registry.get_peer(peer_id)
        if not peer:
            return {"success": False, "error": "Peer not found"}
        artifacts = await self.exchange_engine.pull_knowledge(peer, artifact_types, domain)
        return {
            "success": True,
            "artifacts": [a.to_dict() for a in artifacts],
            "count": len(artifacts),
        }

    async def sync_peers(self, peer_ids: Optional[List[str]] = None) -> dict:
        if peer_ids:
            results = await self.sync_scheduler.sync_selected(peer_ids)
        else:
            results = await self.sync_scheduler.sync_all()
        return {"success": True, "results": results}

    def get_peers(self) -> List[dict]:
        return [p.to_dict() for p in self.peer_registry.get_all_peers()]

    def get_online_peers(self) -> List[dict]:
        return [p.to_dict() for p in self.peer_registry.get_online_peers()]

    def get_trust(self) -> List[dict]:
        return [
            {"aeon_id": pid, "trust": t.score}
            for pid, t in self.trust_engine._records.items()
        ]

    def get_artifacts(self, status: Optional[str] = None) -> List[dict]:
        from core.dcf.models import ArtifactStatus
        if status == "accepted":
            artifacts = self.exchange_engine.get_received_artifacts(ArtifactStatus.ACCEPTED)
        elif status == "rejected":
            artifacts = self.exchange_engine.get_received_artifacts(ArtifactStatus.REJECTED)
        elif status == "pending":
            artifacts = self.exchange_engine.get_received_artifacts(ArtifactStatus.PENDING)
        else:
            artifacts = self.exchange_engine.get_received_artifacts()
        return [a.to_dict() for a in artifacts]

    def get_network_status(self) -> dict:
        peer_stats = self.peer_registry.get_statistics()
        trust_stats = self.trust_engine.get_statistics()
        metrics_snap = self.metrics.get_snapshot()
        return {
            "aeon_id": self._aeon_id,
            "enabled": self._config.enabled,
            "running": self._running,
            "peers": peer_stats,
            "trust": trust_stats,
            "metrics": metrics_snap.to_dict(),
            "config": self._config.to_dict(),
            "uptime": time.time() - metrics_snap.uptime if metrics_snap.uptime > 0 else 0,
        }

    def get_history(self) -> list:
        return self.event_bus_dcf.query_events(limit=200)

    def get_statistics(self) -> dict:
        return {
            "network": self.network_manager.get_statistics(),
            "exchange": self.exchange_engine.get_statistics(),
            "sync": self.sync_scheduler.get_statistics(),
            "metrics": self.metrics.get_statistics(),
            "registry": self.peer_registry.get_statistics(),
        }

    def export_peers(self, filepath: str) -> int:
        return self.peer_discovery.export_peers_json(filepath)

    def import_peers(self, filepath: str) -> list:
        return self.peer_discovery.import_peers_json(filepath)

    def on_event(self, callback: Callable):
        self._on_event.append(callback)

    async def _ccsf_loop(self):
        while self._running:
            await asyncio.sleep(60.0)
            try:
                if self.ccsf.running:
                    self.ccsf.sandbox.cleanup_expired()
                    self.ccsf.threat_detector.cleanup_expired()
                    self.ccsf.identity.cleanup_expired()
            except Exception as exc:
                log.warning("CCSF loop error: %s", exc)

    def get_ccsf_status(self) -> dict:
        return self.ccsf.get_statistics() if self.ccsf.running else {"running": False}

    def get_ccsf_identity(self) -> dict:
        identity = self.ccsf.get_own_identity()
        return identity.to_secure_dict() if identity else {}

    def get_ccsf_audit(self, limit: int = 50) -> list:
        return [e.to_dict() for e in self.ccsf.audit.get_recent(limit)]

    def get_ccsf_threats(self) -> list:
        return [e.to_dict() for e in self.ccsf.threat_detector.get_events()]

    def get_ccsf_sandbox(self) -> list:
        return [e.to_dict() for e in self.ccsf.sandbox.get_all_entries()]

    def get_ccsf_ids_events(self) -> list:
        return [e.to_dict() for e in self.ccsf.ids.get_recent_events()]

    def get_ccsf_trust_scores(self) -> dict:
        return self.ccsf.trust.get_all_scores()

    def save_state(self, path: str = "") -> bool:
        save_path = path or os.path.join(self._config.data_dir, "dcf_state.json")
        try:
            state = {
                "aeon_id": self._aeon_id,
                "timestamp": time.time(),
                "peers": [p.to_dict() for p in self.peer_registry.get_all_peers()],
                "trust": self.trust_engine.export_state(),
                "metrics": self.metrics.get_snapshot().to_dict(),
            }
            if not write_state_artifact(save_path, state, indent=2, default=str, artifact="dcf_state.json"):
                return False
            self.ccsf.save_state()
            return True
        except Exception as exc:
            log.warning("Failed to save DCF state: %s", exc)
            return False

    def load_state(self, path: str = "") -> bool:
        load_path = path or os.path.join(self._config.data_dir, "dcf_state.json")
        if not os.path.exists(load_path):
            return False
        try:
            with open(load_path) as f:
                state = json.load(f)
            for peer_data in state.get("peers", []):
                from core.dcf.models import PeerInfo
                self.peer_registry.register(PeerInfo.from_dict(peer_data))
            self.trust_engine.import_state(state.get("trust", {}))
            self.ccsf.load_state()
            return True
        except Exception as exc:
            log.warning("Failed to load DCF state: %s", exc)
            return False
