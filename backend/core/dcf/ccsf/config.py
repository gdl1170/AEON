from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CCSFConfig:
    enabled: bool = True
    identity_rotation_interval: int = 86400
    certificate_validity_days: int = 365
    max_certificates_per_peer: int = 5
    allow_web_of_trust: bool = True
    require_mtls: bool = True
    require_artifact_signature: bool = True
    require_artifact_hash: bool = True

    trust_initial_score: float = 0.5
    trust_min_score: float = 0.0
    trust_max_score: float = 1.0
    trust_learning_rate: float = 0.1
    trust_decay_interval: int = 86400
    trust_decay_factor: float = 0.95

    sandbox_enabled: bool = True
    sandbox_duration: int = 86400
    sandbox_min_peer_validations: int = 2
    sandbox_min_tests_passed: int = 3

    threat_detection_enabled: bool = True
    threat_auto_quarantine: bool = True
    threat_reputation_penalty: float = 0.2
    threat_confidence_threshold: float = 0.7

    ids_enabled: bool = True
    ids_window_minutes: int = 60
    ids_deviation_threshold: float = 3.0
    ids_max_messages_per_window: int = 1000
    ids_artifact_rate_threshold: float = 10.0

    audit_enabled: bool = True
    audit_max_entries: int = 50000
    audit_require_hash: bool = True

    anti_replay_window: int = 300
    anti_replay_cache_size: int = 10000

    policies_path: str = ""
    data_dir: str = "data/ccsf"
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> CCSFConfig:
        return cls(
            enabled=os.environ.get("CCSF_ENABLED", "true").lower() == "true",
            identity_rotation_interval=int(os.environ.get("CCSF_KEY_ROTATION", "86400")),
            require_mtls=os.environ.get("CCSF_REQUIRE_MTLS", "true").lower() == "true",
            require_artifact_signature=os.environ.get("CCSF_REQUIRE_SIGNATURE", "true").lower() == "true",
            sandbox_enabled=os.environ.get("CCSF_SANDBOX_ENABLED", "true").lower() == "true",
            threat_detection_enabled=os.environ.get("CCSF_THREAT_DETECTION", "true").lower() == "true",
            ids_enabled=os.environ.get("CCSF_IDS_ENABLED", "true").lower() == "true",
            audit_enabled=os.environ.get("CCSF_AUDIT_ENABLED", "true").lower() == "true",
            data_dir=os.environ.get("CCSF_DATA_DIR", "data/ccsf"),
            log_level=os.environ.get("CCSF_LOG_LEVEL", "INFO"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
