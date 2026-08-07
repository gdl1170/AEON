from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SnapshotType(str, Enum):
    EMPTY = "empty"
    FOUNDATION = "foundation"
    SCHOLAR = "scholar"
    DOMAIN_EXPERT = "domain_expert"
    ENTERPRISE = "enterprise"
    PERSONAL = "personal"


class BirthReason(str, Enum):
    COLD_START = "cold_start"
    SNAPSHOT_LOAD = "snapshot_load"
    BRANCH = "branch"
    MERGE = "merge"
    IMPORT = "import"
    RECOVERY = "recovery"


@dataclass
class SnapshotVersion:
    major: int = 1
    minor: int = 0
    patch: int = 0

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def to_dict(self) -> Dict:
        return {"major": self.major, "minor": self.minor, "patch": self.patch}

    @classmethod
    def from_str(cls, s: str) -> SnapshotVersion:
        parts = s.split(".")
        return cls(
            major=int(parts[0]) if len(parts) > 0 else 1,
            minor=int(parts[1]) if len(parts) > 1 else 0,
            patch=int(parts[2]) if len(parts) > 2 else 0,
        )


@dataclass
class SnapshotManifest:
    integrity_hash: str = ""
    signature: Optional[str] = None
    signing_key_id: Optional[str] = None
    encrypted: bool = False
    encryption_algorithm: Optional[str] = None
    size_bytes: int = 0
    compatible_releases: List[str] = field(default_factory=lambda: [">=1.0.0"])
    required_migration: Optional[str] = None

    @classmethod
    def compute_hash(cls, data: Dict) -> str:
        raw = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def to_dict(self) -> Dict:
        return {
            "integrity_hash": self.integrity_hash,
            "signature": self.signature,
            "signing_key_id": self.signing_key_id,
            "encrypted": self.encrypted,
            "encryption_algorithm": self.encryption_algorithm,
            "size_bytes": self.size_bytes,
            "compatible_releases": self.compatible_releases,
            "required_migration": self.required_migration,
        }


@dataclass
class BirthConfig:
    birth_type: SnapshotType = SnapshotType.EMPTY
    domain_expertise: Optional[str] = None
    organization_pack_ids: List[str] = field(default_factory=list)
    domain_pack_ids: List[str] = field(default_factory=list)
    name: str = ""
    description: str = ""


@dataclass
class DomainExpertProfile:
    domain: str
    understanding_level: float = 0.85
    ontology_depth: int = 5
    causal_model_complexity: float = 0.8
    concept_count: int = 50
    description: str = ""

    def to_dict(self) -> Dict:
        return {
            "domain": self.domain,
            "understanding_level": self.understanding_level,
            "ontology_depth": self.ontology_depth,
            "causal_model_complexity": self.causal_model_complexity,
            "concept_count": self.concept_count,
            "description": self.description,
        }

    @classmethod
    def samples(cls) -> List[DomainExpertProfile]:
        return [
            cls(domain="medical", understanding_level=0.90, ontology_depth=7, description="Diagnosi, patologie, farmacologia, anatomia clinica"),
            cls(domain="legal", understanding_level=0.85, ontology_depth=6, description="Diritto civile, penale, contrattuale, precedenti"),
            cls(domain="engineering", understanding_level=0.88, ontology_depth=5, description="Ingegneria meccanica, elettrica, civile, dei materiali"),
            cls(domain="finance", understanding_level=0.85, ontology_depth=5, description="Mercati finanziari, analisi, risk management, banking"),
            cls(domain="scientific_research", understanding_level=0.90, ontology_depth=6, description="Metodo scientifico, peer review, pubblicazioni, laboratorio"),
            cls(domain="education", understanding_level=0.85, ontology_depth=4, description="Pedagogia, curriculum, didattica, valutazione"),
            cls(domain="manufacturing", understanding_level=0.80, ontology_depth=4, description="Produzione, supply chain, qualità, automazione"),
        ]


@dataclass
class LineageNode:
    snapshot_id: str
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    creation_reason: str = "cold_start"
    major_learning_events: List[str] = field(default_factory=list)
    identity_changes: List[str] = field(default_factory=list)
    knowledge_growth: float = 0.0
    understanding_growth: float = 0.0
    experience_count: int = 0
    avg_understanding: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "snapshot_id": self.snapshot_id,
            "parent": self.parent,
            "children": self.children,
            "creation_reason": self.creation_reason,
            "major_learning_events": self.major_learning_events[-20:],
            "identity_changes": self.identity_changes[-20:],
            "knowledge_growth": round(self.knowledge_growth, 4),
            "understanding_growth": round(self.understanding_growth, 4),
            "experience_count": self.experience_count,
            "avg_understanding": round(self.avg_understanding, 4),
            "timestamp": self.timestamp,
        }


@dataclass
class EnhancedCognitiveSnapshot:
    snapshot_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    lineage_id: str = ""
    name: str = ""
    description: str = ""
    snap_type: SnapshotType = SnapshotType.PERSONAL
    version: SnapshotVersion = field(default_factory=SnapshotVersion)
    creation_date: float = field(default_factory=time.time)
    parent_snapshot: Optional[str] = None
    birth_reason: BirthReason = BirthReason.COLD_START

    genome: Dict[str, Any] = field(default_factory=dict)
    knowledge_state: Dict[str, Any] = field(default_factory=dict)
    belief_state: Dict[str, Any] = field(default_factory=dict)
    understanding_state: Dict[str, Any] = field(default_factory=dict)
    identity_state: Dict[str, Any] = field(default_factory=dict)

    world_model: Dict[str, Any] = field(default_factory=dict)
    causal_models: Dict[str, Any] = field(default_factory=dict)
    memory_index: Dict[str, Any] = field(default_factory=dict)

    goals: List[Dict[str, Any]] = field(default_factory=list)
    values: List[str] = field(default_factory=list)
    ethics: Dict[str, Any] = field(default_factory=dict)

    cognitive_fitness: Dict[str, float] = field(default_factory=dict)
    prediction_accuracy: float = 0.0
    simulation_accuracy: float = 0.0

    manifest: SnapshotManifest = field(default_factory=SnapshotManifest)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "snapshot_id": self.snapshot_id,
            "lineage_id": self.lineage_id,
            "name": self.name,
            "description": self.description[:200],
            "snap_type": self.snap_type.value,
            "version": str(self.version),
            "version_data": self.version.to_dict(),
            "creation_date": self.creation_date,
            "parent_snapshot": self.parent_snapshot,
            "birth_reason": self.birth_reason.value,
            "genome": self.genome,
            "knowledge_state": self.knowledge_state,
            "belief_state": self.belief_state,
            "understanding_state": self.understanding_state,
            "identity_state": self.identity_state,
            "world_model": self.world_model,
            "causal_models": self.causal_models,
            "memory_index": self.memory_index,
            "goals": self.goals,
            "values": self.values,
            "ethics": self.ethics,
            "cognitive_fitness": dict(self.cognitive_fitness),
            "prediction_accuracy": self.prediction_accuracy,
            "simulation_accuracy": self.simulation_accuracy,
            "manifest": self.manifest.to_dict(),
            "metadata": dict(self.metadata),
        }

    def to_export_dict(self) -> Dict:
        d = self.to_dict()
        check_data = {k: v for k, v in d.items() if k != "manifest"}
        computed_hash = SnapshotManifest.compute_hash(check_data)
        export_manifest = self.manifest.to_dict()
        export_manifest["integrity_hash"] = computed_hash
        d["manifest"] = export_manifest
        return d


@dataclass
class SnapshotDiff:
    snapshot_a_id: str
    snapshot_b_id: str
    knowledge_delta: float = 0.0
    understanding_delta: float = 0.0
    prediction_accuracy_delta: float = 0.0
    simulation_accuracy_delta: float = 0.0
    fitness_delta: float = 0.0
    new_domains: List[str] = field(default_factory=list)
    lost_domains: List[str] = field(default_factory=list)
    new_capabilities: List[str] = field(default_factory=list)
    lost_capabilities: List[str] = field(default_factory=list)
    identity_changes: List[str] = field(default_factory=list)
    goal_changes: List[str] = field(default_factory=list)
    value_changes: List[str] = field(default_factory=list)
    learning_events: List[str] = field(default_factory=list)
    age_delta_hours: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "snapshot_a_id": self.snapshot_a_id,
            "snapshot_b_id": self.snapshot_b_id,
            "knowledge_delta": round(self.knowledge_delta, 4),
            "understanding_delta": round(self.understanding_delta, 4),
            "prediction_accuracy_delta": round(self.prediction_accuracy_delta, 4),
            "simulation_accuracy_delta": round(self.simulation_accuracy_delta, 4),
            "fitness_delta": round(self.fitness_delta, 4),
            "new_domains": self.new_domains,
            "lost_domains": self.lost_domains,
            "new_capabilities": self.new_capabilities,
            "lost_capabilities": self.lost_capabilities,
            "identity_changes": self.identity_changes,
            "goal_changes": self.goal_changes,
            "value_changes": self.value_changes,
            "learning_events": self.learning_events,
            "age_delta_hours": round(self.age_delta_hours, 1),
        }


@dataclass
class CognitiveMergeResult:
    success: bool = False
    merged_snapshot_id: Optional[str] = None
    conflicts: List[str] = field(default_factory=list)
    resolved: List[str] = field(default_factory=list)
    unresolved: List[str] = field(default_factory=list)
    coherence_preserved: bool = False
    merged_domains: List[str] = field(default_factory=list)
    fitness_after_merge: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "success": self.success,
            "merged_snapshot_id": self.merged_snapshot_id,
            "conflicts": self.conflicts,
            "resolved": self.resolved,
            "unresolved": self.unresolved,
            "coherence_preserved": self.coherence_preserved,
            "merged_domains": self.merged_domains,
            "fitness_after_merge": round(self.fitness_after_merge, 4),
            "timestamp": self.timestamp,
        }


DOMAIN_EXPERT_PROFILES = DomainExpertProfile.samples()
