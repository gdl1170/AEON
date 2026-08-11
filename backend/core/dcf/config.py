from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional, Set


@dataclass
class DCFConfig:
    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 9100
    aeon_id: str = "AEON-001"

    discovery_type: str = "manual"
    discovery_interval: float = 30.0
    mdsn_service_type: str = "_aeon-dcf._tcp.local."

    heartbeat_interval: float = 10.0
    heartbeat_timeout: float = 30.0
    peer_timeout: float = 60.0
    cleanup_interval: float = 120.0

    trust_decay: float = 0.98
    trust_initial: float = 0.5
    trust_min: float = 0.0
    trust_max: float = 1.0

    sync_interval: float = 60.0
    sync_timeout: float = 30.0
    sync_max_artifacts_per_cycle: int = 50
    sync_compression: bool = True
    sync_delta: bool = True

    artifact_max_size: int = 1_048_576
    artifact_ttl: int = 86400
    artifact_history_size: int = 10000

    message_timeout: float = 10.0
    message_retry_max: int = 3
    message_retry_delay: float = 1.0

    rate_limit_max: int = 100
    rate_limit_window: float = 60.0

    tls_enabled: bool = False
    tls_cert_path: str = ""
    tls_key_path: str = ""

    api_key_required: bool = True
    api_key: str = ""

    signing_enabled: bool = True
    signing_key: str = ""

    blacklist: Set[str] = field(default_factory=set)
    whitelist: Set[str] = field(default_factory=set)

    allowed_domains: Set[str] = field(default_factory=set)

    max_peers: int = 100
    max_connections: int = 50
    connection_backlog: int = 10

    prometheus_enabled: bool = False
    opentelemetry_enabled: bool = False

    log_level: str = "INFO"
    data_dir: str = "data/dcf"

    @classmethod
    def from_env(cls) -> DCFConfig:
        return cls(
            enabled=os.environ.get("DCF_ENABLED", "true").lower() == "true",
            host=os.environ.get("DCF_HOST", "0.0.0.0"),
            port=int(os.environ.get("DCF_PORT", "9100")),
            aeon_id=os.environ.get("AEON_ID", "AEON-001"),
            discovery_type=os.environ.get("DCF_DISCOVERY_TYPE", "manual"),
            heartbeat_interval=float(os.environ.get("DCF_HEARTBEAT_INTERVAL", "10.0")),
            sync_interval=float(os.environ.get("DCF_SYNC_INTERVAL", "60.0")),
            api_key_required=os.environ.get("DCF_API_KEY_REQUIRED", "true").lower() == "true",
            api_key=os.environ.get("DCF_API_KEY", ""),
            tls_enabled=os.environ.get("DCF_TLS_ENABLED", "false").lower() == "true",
            data_dir=os.environ.get("DCF_DATA_DIR", "data/dcf"),
            log_level=os.environ.get("DCF_LOG_LEVEL", "INFO"),
        )

    def to_dict(self) -> dict:
        return {
            "enabled": self.enabled,
            "host": self.host,
            "port": self.port,
            "aeon_id": self.aeon_id,
            "discovery_type": self.discovery_type,
            "discovery_interval": self.discovery_interval,
            "heartbeat_interval": self.heartbeat_interval,
            "heartbeat_timeout": self.heartbeat_timeout,
            "peer_timeout": self.peer_timeout,
            "cleanup_interval": self.cleanup_interval,
            "trust_decay": self.trust_decay,
            "trust_initial": self.trust_initial,
            "sync_interval": self.sync_interval,
            "sync_timeout": self.sync_timeout,
            "sync_max_artifacts_per_cycle": self.sync_max_artifacts_per_cycle,
            "sync_compression": self.sync_compression,
            "sync_delta": self.sync_delta,
            "artifact_max_size": self.artifact_max_size,
            "artifact_ttl": self.artifact_ttl,
            "rate_limit_max": self.rate_limit_max,
            "rate_limit_window": self.rate_limit_window,
            "tls_enabled": self.tls_enabled,
            "api_key_required": self.api_key_required,
            "signing_enabled": self.signing_enabled,
            "max_peers": self.max_peers,
            "max_connections": self.max_connections,
            "log_level": self.log_level,
            "data_dir": self.data_dir,
        }
