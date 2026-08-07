from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ExportStatus(str, Enum):
    LOCKED = "locked"
    AVAILABLE = "available"
    EXPORTED = "exported"
    IMPORTED = "imported"


class CertificateStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"


class AuditEventType(str, Enum):
    EXPORT_CREATED = "export.created"
    EXPORT_VERIFIED = "export.verified"
    EXPORT_READ = "export.read"
    EXPORT_DELETED = "export.deleted"
    EXPORT_IMPORTED = "export.imported"
    EXPORT_DUPLICATED = "export.duplicated"
    CERTIFICATE_GENERATED = "certificate.generated"
    CERTIFICATE_REVOKED = "certificate.revoked"
    IMPORT_VALIDATED = "import.validated"
    IMPORT_LOADED = "import.loaded"
    SNAPSHOT_CREATED = "snapshot.created"


class TargetSystem(str, Enum):
    AEON = "AEON"
    LLM = "LLM"
    ROBOT = "ROBOT"
    DIGITAL_TWIN = "DIGITAL_TWIN"


@dataclass
class CognitiveParameters:
    reasoning: float = 0.0
    learning: float = 0.0
    memory: float = 0.0
    knowledge: float = 0.0
    adaptation: float = 0.0
    self_reflection: float = 0.0
    autonomy: float = 0.0
    social_intelligence: float = 0.0
    decision_reliability: float = 0.0
    security_maturity: float = 0.0

    @property
    def all_params(self) -> Dict[str, float]:
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}

    @property
    def min_param(self) -> float:
        return min(self.all_params.values())

    def to_dict(self) -> Dict[str, float]:
        return self.all_params

    @classmethod
    def from_dict(cls, data: Dict[str, float]) -> CognitiveParameters:
        return cls(**{k: v for k, v in data.items() if hasattr(cls, k)})

    def check_threshold(self, min_val: float = 70.0) -> List[str]:
        below = []
        for k, v in self.all_params.items():
            if v < min_val:
                below.append(f"{k}: {v}% < {min_val}%")
        return below


@dataclass
class EvolutionReadinessResult:
    aeon_id: str
    evolution_score: float
    parameters: CognitiveParameters
    export_status: ExportStatus
    below_threshold_params: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aeon_id": self.aeon_id,
            "evolution_score": round(self.evolution_score, 2),
            "parameters": self.parameters.to_dict(),
            "export_status": self.export_status.value,
            "below_threshold_params": self.below_threshold_params,
            "timestamp": self.timestamp,
        }


@dataclass
class EvolutionCertificate:
    aeon_id: str
    version: str = "1.0"
    creation_date: float = field(default_factory=time.time)
    evolution_score: float = 0.0
    training_cycles: int = 0
    knowledge_size: int = 0
    memory_size: int = 0
    capabilities: List[str] = field(default_factory=list)
    security_validation: str = ""
    integrity_hash: str = ""
    digital_signature: str = ""
    certificate_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: CertificateStatus = CertificateStatus.ACTIVE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "certificate_id": self.certificate_id,
            "aeon_id": self.aeon_id,
            "version": self.version,
            "creation_date": self.creation_date,
            "evolution_score": round(self.evolution_score, 2),
            "training_cycles": self.training_cycles,
            "knowledge_size": self.knowledge_size,
            "memory_size": self.memory_size,
            "capabilities": self.capabilities,
            "security_validation": self.security_validation,
            "integrity_hash": self.integrity_hash,
            "digital_signature": self.digital_signature[:32] + "..." if self.digital_signature else "",
            "status": self.status.value,
        }

    def to_full_dict(self) -> Dict[str, Any]:
        d = self.to_dict()
        d["digital_signature"] = self.digital_signature
        d["integrity_hash"] = self.integrity_hash
        return d


@dataclass
class AeonManifest:
    type: str = "AEON_COGNITIVE_STATE_EXPORT"
    version: str = "1.0"
    aeon_id: str = ""
    evolution_score: float = 0.0
    created: float = field(default_factory=time.time)
    size: int = 0
    compatibility: List[str] = field(default_factory=lambda: ["AEON", "LLM", "ROBOT", "DIGITAL_TWIN"])
    signature: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "version": self.version,
            "aeon_id": self.aeon_id,
            "evolution_score": round(self.evolution_score, 2),
            "created": self.created,
            "size": self.size,
            "compatibility": self.compatibility,
            "signature": self.signature,
        }


@dataclass
class AeonExport:
    export_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    aeon_id: str = ""
    version: int = 1
    filename: str = ""
    filepath: str = ""
    manifest: Optional[AeonManifest] = None
    certificate: Optional[EvolutionCertificate] = None
    parameters: Optional[CognitiveParameters] = None
    evolution_score: float = 0.0
    size_bytes: int = 0
    integrity_hash: str = ""
    digital_signature: str = ""
    created_at: float = field(default_factory=time.time)
    status: ExportStatus = ExportStatus.AVAILABLE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "export_id": self.export_id,
            "aeon_id": self.aeon_id,
            "version": self.version,
            "filename": self.filename,
            "evolution_score": round(self.evolution_score, 2),
            "size_bytes": self.size_bytes,
            "integrity_hash": self.integrity_hash[:16] if self.integrity_hash else "",
            "created_at": self.created_at,
            "status": self.status.value,
        }

    def to_full_dict(self) -> Dict[str, Any]:
        d = self.to_dict()
        d["manifest"] = self.manifest.to_dict() if self.manifest else None
        d["certificate"] = self.certificate.to_dict() if self.certificate else None
        d["parameters"] = self.parameters.to_dict() if self.parameters else None
        d["filepath"] = self.filepath
        d["digital_signature"] = self.digital_signature
        return d


@dataclass
class SnapshotDelta:
    version: int
    timestamp: float
    evolution_score: float
    score_change: float
    cognitive_growth: str
    size_bytes: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "timestamp": self.timestamp,
            "evolution_score": round(self.evolution_score, 2),
            "score_change": round(self.score_change, 2),
            "cognitive_growth": self.cognitive_growth,
            "size_bytes": self.size_bytes,
        }


@dataclass
class AeonVaultEntry:
    export_id: str
    aeon_id: str
    filename: str
    version: int
    evolution_score: float
    size_bytes: int
    created_at: float
    integrity_hash: str
    digital_signature: str
    status: ExportStatus
    certificate_status: CertificateStatus
    tags: List[str] = field(default_factory=list)
    password_protected: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "export_id": self.export_id,
            "aeon_id": self.aeon_id,
            "filename": self.filename,
            "version": self.version,
            "evolution_score": round(self.evolution_score, 2),
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
            "integrity_hash": self.integrity_hash[:16],
            "status": self.status.value,
            "certificate_status": self.certificate_status.value,
            "tags": self.tags,
            "password_protected": self.password_protected,
        }


@dataclass
class AuditEntry:
    event_type: AuditEventType
    user: str
    aeon_id: str
    export_id: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    hash_value: str = ""
    signature: str = ""
    timestamp: float = field(default_factory=time.time)
    entry_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "event_type": self.event_type.value,
            "user": self.user,
            "aeon_id": self.aeon_id,
            "export_id": self.export_id,
            "timestamp": self.timestamp,
            "details": self.details,
            "hash": self.hash_value[:16] if self.hash_value else "",
        }


@dataclass
class CompatibilityResult:
    target_system: TargetSystem
    compatible: bool
    score: float
    warnings: List[str] = field(default_factory=list)
    required_conversions: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_system": self.target_system.value,
            "compatible": self.compatible,
            "score": round(self.score, 2),
            "warnings": self.warnings,
            "required_conversions": self.required_conversions,
        }
