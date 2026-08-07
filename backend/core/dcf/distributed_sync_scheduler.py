from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, List, Optional, Set

from core.dcf.models import CognitiveArtifact, PeerInfo, PeerStatus, SyncState

log = logging.getLogger("aeon.dcf.sync")


class DistributedSyncScheduler:
    def __init__(self, config: object, registry: object, network: object, exchange: object, event_bus: object):
        self._config = config
        self._registry = registry
        self._network = network
        self._exchange = exchange
        self._event_bus = event_bus
        self._sync_states: Dict[str, SyncState] = {}
        self._running = False

    async def start(self):
        self._running = True
        log.info("Sync scheduler started")

    async def stop(self):
        self._running = False
        log.info("Sync scheduler stopped")

    async def sync_with_peer(self, peer: PeerInfo) -> str:
        state = self._get_or_create_state(peer.aeon_id)
        if state.in_progress:
            return "already_in_progress"

        state.in_progress = True
        self._event_bus.publish_dcf_event("sync.started", {
            "peer_id": peer.aeon_id,
            "timestamp": time.time(),
        })

        try:
            new_artifacts = await self._exchange.pull_knowledge(
                peer,
                limit=self._config.sync_max_artifacts_per_cycle,
            )

            accepted = 0
            for artifact in new_artifacts:
                if self._exchange.receive_artifact(artifact):
                    accepted += 1
                    state.last_artifact_id = artifact.artifact_id

            state.artifacts_synced += accepted
            state.last_sync = time.time()
            state.errors = 0
            state.status = "completed"

            self._event_bus.publish_dcf_event("sync.completed", {
                "peer_id": peer.aeon_id,
                "artifacts_received": len(new_artifacts),
                "artifacts_accepted": accepted,
                "duration": time.time() - state.last_sync,
            })

            log.info("Synced with %s: %d/%d accepted", peer.aeon_id, accepted, len(new_artifacts))
            return "completed"

        except Exception as exc:
            state.errors += 1
            state.status = "failed"
            log.warning("Sync with %s failed: %s", peer.aeon_id, exc)

            self._event_bus.publish_dcf_event("sync.failed", {
                "peer_id": peer.aeon_id,
                "error": str(exc),
                "timestamp": time.time(),
            })
            return "failed"

        finally:
            state.in_progress = False

    async def sync_all(self) -> Dict[str, str]:
        results = {}
        peers = self._registry.get_online_peers()
        for peer in peers:
            results[peer.aeon_id] = await self.sync_with_peer(peer)
        return results

    async def sync_selected(self, peer_ids: List[str]) -> Dict[str, str]:
        results = {}
        for pid in peer_ids:
            peer = self._registry.get_peer(pid)
            if peer:
                results[pid] = await self.sync_with_peer(peer)
            else:
                results[pid] = "peer_not_found"
        return results

    def get_sync_state(self, peer_id: str) -> Optional[SyncState]:
        return self._sync_states.get(peer_id)

    def get_all_sync_states(self) -> Dict[str, SyncState]:
        return dict(self._sync_states)

    def get_statistics(self) -> dict:
        states = list(self._sync_states.values())
        total_synced = sum(s.artifacts_synced for s in states)
        total_errors = sum(s.errors for s in states)
        in_progress = sum(1 for s in states if s.in_progress)
        return {
            "total_peers_synced": len(states),
            "total_artifacts_synced": total_synced,
            "total_errors": total_errors,
            "in_progress": in_progress,
        }

    async def periodic_sync(self):
        while self._running:
            await asyncio.sleep(self._config.sync_interval)
            try:
                await self.sync_all()
            except Exception as exc:
                log.warning("Periodic sync error: %s", exc)

    def _get_or_create_state(self, peer_id: str) -> SyncState:
        if peer_id not in self._sync_states:
            self._sync_states[peer_id] = SyncState(peer_id=peer_id)
        return self._sync_states[peer_id]
