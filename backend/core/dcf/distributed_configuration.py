from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from core.dcf.config import DCFConfig

log = logging.getLogger("aeon.dcf.config")


class DistributedConfiguration:
    def __init__(self, config: DCFConfig):
        self._config = config
        self._profile: str = "standard"

    @property
    def config(self) -> DCFConfig:
        return self._config

    def update(self, updates: Dict[str, Any]) -> List[str]:
        applied = []
        for key, value in updates.items():
            if hasattr(self._config, key):
                current = getattr(self._config, key)
                if isinstance(current, set) and isinstance(value, list):
                    setattr(self._config, key, set(value))
                else:
                    setattr(self._config, key, value)
                applied.append(key)
            else:
                log.warning("Unknown config key: %s", key)
        return applied

    def get_effective(self) -> Dict[str, Any]:
        return self._config.to_dict()

    def set_profile(self, profile: str) -> bool:
        profiles = {
            "minimal": {
                "enabled": True,
                "discovery_type": "manual",
                "heartbeat_interval": 30.0,
                "sync_interval": 120.0,
                "rate_limit_max": 20,
            },
            "standard": {
                "enabled": True,
                "discovery_type": "manual",
                "heartbeat_interval": 10.0,
                "sync_interval": 60.0,
                "rate_limit_max": 100,
            },
            "aggressive": {
                "enabled": True,
                "discovery_type": "automatic",
                "heartbeat_interval": 3.0,
                "sync_interval": 15.0,
                "rate_limit_max": 500,
                "sync_max_artifacts_per_cycle": 200,
            },
            "isolated": {
                "enabled": False,
                "discovery_type": "manual",
                "heartbeat_interval": 60.0,
                "sync_interval": 300.0,
            },
        }
        if profile not in profiles:
            return False
        self.update(profiles[profile])
        self._profile = profile
        return True

    def get_profile(self) -> str:
        return self._profile

    def get_available_profiles(self) -> List[str]:
        return ["minimal", "standard", "aggressive", "isolated"]

    def is_enabled(self) -> bool:
        return self._config.enabled

    def set_enabled(self, enabled: bool):
        self._config.enabled = enabled

    def get_config_panel(self) -> Dict[str, Any]:
        return {
            "network": {
                "enabled": self._config.enabled,
                "host": self._config.host,
                "port": self._config.port,
                "tls_enabled": self._config.tls_enabled,
            },
            "discovery": {
                "type": self._config.discovery_type,
                "interval": self._config.discovery_interval,
            },
            "heartbeat": {
                "interval": self._config.heartbeat_interval,
                "timeout": self._config.heartbeat_timeout,
            },
            "sync": {
                "interval": self._config.sync_interval,
                "timeout": self._config.sync_timeout,
                "max_artifacts_per_cycle": self._config.sync_max_artifacts_per_cycle,
                "compression": self._config.sync_compression,
                "delta": self._config.sync_delta,
            },
            "trust": {
                "decay": self._config.trust_decay,
                "initial": self._config.trust_initial,
            },
            "rate_limit": {
                "max": self._config.rate_limit_max,
                "window": self._config.rate_limit_window,
            },
            "security": {
                "api_key_required": self._config.api_key_required,
                "signing_enabled": self._config.signing_enabled,
                "tls_enabled": self._config.tls_enabled,
                "blacklist_count": len(self._config.blacklist),
                "whitelist_count": len(self._config.whitelist),
            },
            "limits": {
                "max_peers": self._config.max_peers,
                "max_connections": self._config.max_connections,
                "artifact_max_size": self._config.artifact_max_size,
            },
            "profile": self._profile,
            "available_profiles": self.get_available_profiles(),
        }
