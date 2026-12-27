from __future__ import annotations

import json
import logging
import socket
import time
from threading import Lock
from typing import Callable, Dict, List, Optional

from core.dcf.models import PeerInfo, PeerStatus
from core.state_artifacts import write_exported_artifact

log = logging.getLogger("aeon.dcf.discovery")


class PeerDiscovery:
    def __init__(self, config: object, registry: object):
        self._config = config
        self._registry = registry
        self._known_hosts: Dict[str, PeerInfo] = {}
        self._lock = Lock()
        self._on_discover: List[Callable[[PeerInfo], None]] = []

    def add_manual_peer(self, hostname: str, port: int, aeon_id: str = "") -> Optional[PeerInfo]:
        try:
            ip = socket.gethostbyname(hostname)
            info = PeerInfo(
                aeon_id=aeon_id or f"manual_{hostname}_{port}",
                hostname=hostname,
                ip_address=ip,
                port=port,
                status=PeerStatus.UNKNOWN,
                discovery_method="manual",
            )
            self._registry.register(info)
            self._notify(info)
            return info
        except socket.gaierror:
            log.warning("Cannot resolve hostname: %s", hostname)
            return None

    def add_peer_from_dict(self, data: dict) -> Optional[PeerInfo]:
        try:
            info = PeerInfo.from_dict(data)
            self._registry.register(info)
            self._notify(info)
            return info
        except Exception as exc:
            log.warning("Failed to add peer from dict: %s", exc)
            return None

    def discover_from_config(self, config_peers: List[dict]) -> List[PeerInfo]:
        discovered = []
        for peer_cfg in config_peers:
            info = self.add_peer_from_dict(peer_cfg)
            if info:
                discovered.append(info)
        return discovered

    def import_peers_json(self, json_path: str) -> List[PeerInfo]:
        try:
            with open(json_path) as f:
                data = json.load(f)
            peers_data = data if isinstance(data, list) else data.get("peers", [])
            return [p for p in (self.add_peer_from_dict(d) for d in peers_data) if p]
        except Exception as exc:
            log.warning("Failed to import peers from %s: %s", json_path, exc)
            return []

    def export_peers_json(self, json_path: str) -> int:
        peers = self._registry.get_all_peers()
        data = {
            "exported_at": time.time(),
            "version": 1,
            "peers": [p.to_dict() for p in peers],
        }
        try:
            # Admin/operator export to an operator-supplied path: authorised
            # explicitly as an EXPORT, never inferred as a sidecar.
            if not write_exported_artifact(json_path, data, indent=2, default=str):
                return 0
            return len(peers)
        except Exception as exc:
            log.warning("Failed to export peers to %s: %s", json_path, exc)
            return 0

    def on_discover(self, callback: Callable[[PeerInfo], None]):
        self._on_discover.append(callback)

    def _notify(self, info: PeerInfo):
        for cb in self._on_discover:
            try:
                cb(info)
            except Exception:
                log.warning("Discovery callback error", exc_info=True)

    def get_known_hosts(self) -> Dict[str, PeerInfo]:
        with self._lock:
            return dict(self._known_hosts)

    def probe_peer(self, hostname: str, port: int, timeout: float = 5.0) -> bool:
        try:
            sock = socket.create_connection((hostname, port), timeout=timeout)
            sock.close()
            return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            return False

    def resolve_peers_in_network(self, subnet_prefix: str, port: int, timeout: float = 2.0) -> List[PeerInfo]:
        discovered = []
        for i in range(1, 255):
            ip = f"{subnet_prefix}.{i}"
            if self.probe_peer(ip, port, timeout):
                info = PeerInfo(
                    aeon_id=f"auto_{ip}_{port}",
                    hostname="",
                    ip_address=ip,
                    port=port,
                    status=PeerStatus.UNKNOWN,
                    discovery_method="subnet_scan",
                )
                self._registry.register(info)
                discovered.append(info)
        return discovered
