from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class AEMLConfig:
    enabled: bool = True
    data_dir: str = "data/aeml"
    vault_dir: str = "data/aeml/vault"
    exports_dir: str = "data/aeml/exports"
    certs_dir: str = "data/aeml/certs"
    audit_dir: str = "data/aeml/audit"

    export_threshold: float = 85.0
    min_param_threshold: float = 70.0

    aep_version: str = "1.0"
    manifest_version: str = "1.0"

    signing_algorithm: str = "Ed25519"
    hash_algorithm: str = "sha256"
    encryption_enabled: bool = False

    audit_max_entries: int = 50000
    max_snapshots_per_aeon: int = 100

    aeon_id: str = "AEON-001"

    @classmethod
    def from_env(cls) -> AEMLConfig:
        return cls(
            enabled=os.environ.get("AEML_ENABLED", "true").lower() == "true",
            data_dir=os.environ.get("AEML_DATA_DIR", "data/aeml"),
            export_threshold=float(os.environ.get("AEML_EXPORT_THRESHOLD", "85.0")),
            hash_algorithm=os.environ.get("AEML_HASH_ALGORITHM", "sha256"),
            encryption_enabled=os.environ.get("AEML_ENCRYPTION_ENABLED", "false").lower() == "true",
            aeon_id=os.environ.get("AEON_ID", "AEON-001"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
