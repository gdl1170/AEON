from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from core.dcf.models import CognitiveArtifact, MessageType, PeerInfo

log = logging.getLogger("aeon.dcf.remote_state")


class RemoteStateManager:
    def __init__(self, config: object, registry: object, network_manager: object, trust_engine: object):
        self._config = config
        self._registry = registry
        self._network = network_manager
        self._trust = trust_engine
        self._remote_metrics_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_ttl = 30.0

    async def query_remote_state(self, peer: PeerInfo) -> Optional[Dict[str, Any]]:
        cache_key = peer.aeon_id
        cached = self._remote_metrics_cache.get(cache_key)
        if cached and time.time() - cached.get("_cached_at", 0) < self._cache_ttl:
            return cached

        message = type(
            "DCMessage",
            (),
            {
                "message_type": MessageType.PEER_INFO,
                "source_id": self._network._own_id,
                "target_id": peer.aeon_id,
                "payload": {"request": "state_summary"},
            },
        )()
        response = await self._network.send_message(peer, message)

        if response and response.payload:
            state = response.payload
            state["_cached_at"] = time.time()
            self._remote_metrics_cache[cache_key] = state
            return state
        return None

    async def get_peer_capabilities(self, peer: PeerInfo) -> Dict[str, float]:
        state = await self.query_remote_state(peer)
        if state:
            return state.get("capabilities", {})
        return {}

    async def get_peer_cognitive_level(self, peer: PeerInfo) -> float:
        state = await self.query_remote_state(peer)
        if state:
            return state.get("cognitive_level", 0.0)
        return 0.0

    async def compare_capabilities(
        self, peer: PeerInfo, own_capabilities: Dict[str, float]
    ) -> Dict[str, float]:
        peer_caps = await self.get_peer_capabilities(peer)
        diffs = {}
        all_keys = set(own_capabilities.keys()) | set(peer_caps.keys())
        for key in all_keys:
            mine = own_capabilities.get(key, 0.0)
            theirs = peer_caps.get(key, 0.0)
            diffs[key] = theirs - mine
        return diffs

    async def query_peers_by_capability(
        self, capability: str, min_value: float = 0.7
    ) -> List[PeerInfo]:
        results = []
        for peer in self._registry.get_online_peers():
            caps = await self.get_peer_capabilities(peer)
            if caps.get(capability, 0.0) >= min_value:
                results.append(peer)
        return results

    def invalidate_cache(self, peer_id: Optional[str] = None):
        if peer_id:
            self._remote_metrics_cache.pop(peer_id, None)
        else:
            self._remote_metrics_cache.clear()

    def get_statistics(self) -> dict:
        return {
            "cached_peers": len(self._remote_metrics_cache),
            "cache_ttl": self._cache_ttl,
        }
