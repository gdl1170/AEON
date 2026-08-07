from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Callable, Dict, List, Optional, Set

from core.dcf.models import PeerConnection, PeerInfo, PeerStatus, TrustRecord

log = logging.getLogger("aeon.dcf.registry")


class PeerRegistry:
    def __init__(self, config: Optional[object] = None):
        self._peers: Dict[str, PeerInfo] = {}
        self._connections: Dict[str, PeerConnection] = {}
        self._trust: Dict[str, TrustRecord] = {}
        self._lock = Lock()
        self._on_change: List[Callable[[str, str], None]] = []
        self._max_peers = getattr(config, "max_peers", 100) if config else 100
        self._peer_timeout = getattr(config, "peer_timeout", 60.0) if config else 60.0

    def register(self, info: PeerInfo) -> bool:
        with self._lock:
            existing = self._peers.get(info.aeon_id)
            if existing:
                old_status = existing.status
                existing.hostname = info.hostname or existing.hostname
                existing.ip_address = info.ip_address or existing.ip_address
                existing.port = info.port or existing.port
                existing.version = info.version or existing.version
                existing.capabilities = info.capabilities or existing.capabilities
                existing.cognitive_level = info.cognitive_level or existing.cognitive_level
                existing.maturity = info.maturity or existing.maturity
                existing.status = info.status
                existing.last_seen = time.time()
                existing.latency = info.latency if info.latency > 0 else existing.latency
                existing.tags.update(info.tags)
                if old_status != info.status.value:
                    self._notify(info.aeon_id, f"status:{info.status.value}")
                return False
            else:
                if len(self._peers) >= self._max_peers:
                    log.warning("Peer registry full (%d), rejecting %s", self._max_peers, info.aeon_id)
                    return False
                self._peers[info.aeon_id] = info
                self._trust[info.aeon_id] = TrustRecord(peer_id=info.aeon_id, score=info.trust_score)
                self._notify(info.aeon_id, "registered")
                return True

    def unregister(self, aeon_id: str) -> bool:
        with self._lock:
            if aeon_id in self._peers:
                del self._peers[aeon_id]
                self._connections.pop(aeon_id, None)
                self._trust.pop(aeon_id, None)
                self._notify(aeon_id, "unregistered")
                return True
            return False

    def get_peer(self, aeon_id: str) -> Optional[PeerInfo]:
        with self._lock:
            return self._peers.get(aeon_id)

    def get_all_peers(self) -> List[PeerInfo]:
        with self._lock:
            return list(self._peers.values())

    def get_online_peers(self) -> List[PeerInfo]:
        with self._lock:
            return [p for p in self._peers.values() if p.status == PeerStatus.ONLINE]

    def get_offline_peers(self) -> List[PeerInfo]:
        with self._lock:
            return [p for p in self._peers.values() if p.status == PeerStatus.OFFLINE]

    def update_status(self, aeon_id: str, status: PeerStatus) -> bool:
        with self._lock:
            peer = self._peers.get(aeon_id)
            if peer:
                old_status = peer.status
                peer.status = status
                if status == PeerStatus.ONLINE or status == PeerStatus.OFFLINE:
                    peer.last_seen = time.time()
                if old_status != status:
                    self._notify(aeon_id, f"status:{status.value}")
                return True
            return False

    def update_latency(self, aeon_id: str, latency: float) -> bool:
        with self._lock:
            peer = self._peers.get(aeon_id)
            if peer:
                peer.latency = latency
                return True
            return False

    def record_connection(self, aeon_id: str, url: str) -> PeerConnection:
        with self._lock:
            conn = PeerConnection(peer_id=aeon_id, url=url)
            self._connections[aeon_id] = conn
            return conn

    def get_connection(self, aeon_id: str) -> Optional[PeerConnection]:
        with self._lock:
            return self._connections.get(aeon_id)

    def update_connection_activity(self, aeon_id: str, sent: int = 0, received: int = 0, bytes_s: int = 0, bytes_r: int = 0):
        with self._lock:
            conn = self._connections.get(aeon_id)
            if conn:
                conn.last_activity = time.time()
                conn.messages_sent += sent
                conn.messages_received += received
                conn.bytes_sent += bytes_s
                conn.bytes_received += bytes_r

    def get_trust(self, aeon_id: str) -> Optional[TrustRecord]:
        with self._lock:
            return self._trust.get(aeon_id)

    def get_all_trust(self) -> Dict[str, TrustRecord]:
        with self._lock:
            return dict(self._trust)

    def update_trust(self, aeon_id: str, record: TrustRecord):
        with self._lock:
            self._trust[aeon_id] = record

    def cleanup_stale(self) -> int:
        removed = 0
        now = time.time()
        with self._lock:
            stale = [
                pid for pid, peer in self._peers.items()
                if peer.status != PeerStatus.ONLINE
                and (now - peer.last_seen) > self._peer_timeout * 3
            ]
            for pid in stale:
                self._peers.pop(pid, None)
                self._connections.pop(pid, None)
                self._trust.pop(pid, None)
                removed += 1
        if removed:
            log.info("Cleaned up %d stale peers", removed)
        return removed

    def on_change(self, callback: Callable[[str, str], None]):
        self._on_change.append(callback)

    def _notify(self, aeon_id: str, event: str):
        for cb in self._on_change:
            try:
                cb(aeon_id, event)
            except Exception:
                log.warning("Peer registry callback error", exc_info=True)

    def search(self, query: str) -> List[PeerInfo]:
        q = query.lower()
        with self._lock:
            return [
                p for p in self._peers.values()
                if q in p.aeon_id.lower()
                or q in p.hostname.lower()
                or q in p.ip_address
                or q in str(p.tags)
            ]

    def get_statistics(self) -> dict:
        with self._lock:
            online = sum(1 for p in self._peers.values() if p.status == PeerStatus.ONLINE)
            offline = sum(1 for p in self._peers.values() if p.status == PeerStatus.OFFLINE)
            return {
                "total": len(self._peers),
                "online": online,
                "offline": offline,
                "connections": len(self._connections),
                "max_peers": self._max_peers,
            }

    def get_state(self) -> dict:
        with self._lock:
            return {
                "peers": {pid: p.to_dict() for pid, p in self._peers.items()},
                "connections": {
                    cid: {
                        "peer_id": c.peer_id,
                        "connected_at": c.connected_at,
                        "last_activity": c.last_activity,
                        "messages_sent": c.messages_sent,
                        "messages_received": c.messages_received,
                    }
                    for cid, c in self._connections.items()
                },
                "trust_scores": {
                    pid: t.score for pid, t in self._trust.items()
                },
            }
