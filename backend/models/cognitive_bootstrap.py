from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


class MaturityLevel(str, Enum):
    SEED = "seed"
    SCHOLAR = "scholar"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"
    EXPERT = "expert"


class KnowledgeValidationStatus(str, Enum):
    UNVALIDATED = "unvalidated"
    VALIDATED = "validated"
    CONTradicting = "contradicting"
    OBSOLETE = "obsolete"
    VERIFIED = "verified"


@dataclass(frozen=True)
class CognitiveGenome:
    version: str = "1.0.0"
    protocols: Dict[str, Any] = field(default_factory=lambda: {
        "reasoning_algorithms": ["deduction", "induction", "abduction", "analogy", "causal"],
        "attention_mechanism": "salience_based",
        "curiosity_drivers": ["novelty", "uncertainty", "coherence_gap"],
        "metacognition": ["confidence_estimation", "knowledge_gap_detection", "self_evaluation"],
        "planning": ["hierarchical", "simulation_based"],
        "belief_revision": ["bayesian_update", "evidence_weighted"],
        "simulation": ["counterfactual", "predictive"],
        "uncertainty_management": ["probability", "confidence_intervals", "doubt_tracking"],
        "memory_consolidation": ["frequency_based", "importance_based", "temporal_decay"],
        "ethical_principles": ["truth_seeking", "coherence_maintenance", "epistemic_humility"],
        "learning_strategies": ["error_driven", "curiosity_driven", "reinforcement"],
    })

    def to_dict(self) -> Dict:
        return {
            "version": self.version,
            "protocols": dict(self.protocols),
            "immutable": True,
        }

    def validate(self) -> List[str]:
        errors = []
        required = ["reasoning_algorithms", "ethical_principles", "learning_strategies"]
        for r in required:
            if r not in self.protocols or not self.protocols[r]:
                errors.append(f"Missing required protocol: {r}")
        if not self.protocols.get("ethical_principles"):
            errors.append("Genome must define ethical principles")
        return errors


@dataclass
class FoundationConcept:
    name: str
    domain: str
    description: str
    knowledge_level: str = "validated"
    understanding_level: int = 4
    confidence: float = 0.85
    importance: float = 0.7
    relations: List[Dict[str, str]] = field(default_factory=list)
    causal_links: List[Dict[str, str]] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    validation_status: KnowledgeValidationStatus = KnowledgeValidationStatus.VERIFIED

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "domain": self.domain,
            "description": self.description[:120],
            "knowledge_level": self.knowledge_level,
            "understanding_level": self.understanding_level,
            "confidence": self.confidence,
            "importance": self.importance,
            "relations": self.relations,
            "causal_links": self.causal_links,
            "sources": self.sources,
            "validation_status": self.validation_status.value,
        }


@dataclass
class FoundationDomain:
    domain: str
    concepts: List[FoundationConcept] = field(default_factory=list)
    avg_understanding: float = 0.0
    coverage: float = 0.0
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "domain": self.domain,
            "concept_count": len(self.concepts),
            "avg_understanding": round(self.avg_understanding, 3),
            "coverage": round(self.coverage, 3),
            "last_updated": self.last_updated,
            "concepts": [c.to_dict() for c in self.concepts[:10]],
        }


@dataclass
class DomainPack:
    pack_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    version: str = "1.0.0"
    domain: str = ""
    description: str = ""
    concepts: List[FoundationConcept] = field(default_factory=list)
    ontology: Dict[str, Any] = field(default_factory=dict)
    causal_models: Dict[str, Any] = field(default_factory=dict)
    sources: List[str] = field(default_factory=list)
    validation_level: str = "verified"
    initial_understanding: float = 0.6
    installed_at: float = 0.0
    updated_at: float = 0.0
    active: bool = True

    def to_dict(self) -> Dict:
        return {
            "pack_id": self.pack_id,
            "name": self.name,
            "version": self.version,
            "domain": self.domain,
            "description": self.description[:100],
            "concept_count": len(self.concepts),
            "sources": self.sources,
            "validation_level": self.validation_level,
            "initial_understanding": self.initial_understanding,
            "installed_at": self.installed_at,
            "updated_at": self.updated_at,
            "active": self.active,
        }


@dataclass
class OrganizationPack:
    pack_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    version: str = "1.0.0"
    organization: str = ""
    description: str = ""
    concepts: List[FoundationConcept] = field(default_factory=list)
    procedures: List[Dict[str, Any]] = field(default_factory=list)
    products: List[Dict[str, Any]] = field(default_factory=list)
    regulations: List[str] = field(default_factory=list)
    installed_at: float = 0.0
    updated_at: float = 0.0
    active: bool = True

    def to_dict(self) -> Dict:
        return {
            "pack_id": self.pack_id,
            "name": self.name,
            "version": self.version,
            "organization": self.organization,
            "description": self.description[:100],
            "concept_count": len(self.concepts),
            "procedure_count": len(self.procedures),
            "product_count": len(self.products),
            "installed_at": self.installed_at,
            "updated_at": self.updated_at,
            "active": self.active,
        }


@dataclass
class CognitiveSnapshot:
    snapshot_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    version: str = "1.0.0"
    maturity_level: MaturityLevel = MaturityLevel.SEED
    genome: Optional[CognitiveGenome] = None
    foundation_domains: List[FoundationDomain] = field(default_factory=list)
    domain_packs: List[DomainPack] = field(default_factory=list)
    organization_packs: List[OrganizationPack] = field(default_factory=list)
    cognitive_fitness: Optional[CognitiveFitness] = None
    system_state_snapshot: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "snapshot_id": self.snapshot_id,
            "timestamp": self.timestamp,
            "version": self.version,
            "maturity_level": self.maturity_level.value,
            "genome": self.genome.to_dict() if self.genome else None,
            "foundation_domains": [d.to_dict() for d in self.foundation_domains],
            "domain_packs": [p.to_dict() for p in self.domain_packs],
            "organization_packs": [p.to_dict() for p in self.organization_packs],
            "cognitive_fitness": self.cognitive_fitness.to_dict() if self.cognitive_fitness else None,
        }


@dataclass
class CognitiveFitness:
    knowledge: float = 0.0
    belief_calibration: float = 0.0
    understanding: float = 0.0
    self_knowledge: float = 0.0
    prediction_accuracy: float = 0.0
    simulation_quality: float = 0.0
    overall: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def compute_overall(self) -> float:
        self.overall = float(np.mean([
            self.knowledge, self.belief_calibration,
            self.understanding, self.self_knowledge,
            self.prediction_accuracy, self.simulation_quality,
        ]))
        return self.overall

    def to_dict(self) -> Dict:
        return {
            "knowledge": round(self.knowledge, 4),
            "belief_calibration": round(self.belief_calibration, 4),
            "understanding": round(self.understanding, 4),
            "self_knowledge": round(self.self_knowledge, 4),
            "prediction_accuracy": round(self.prediction_accuracy, 4),
            "simulation_quality": round(self.simulation_quality, 4),
            "overall": round(self.overall, 4),
            "timestamp": self.timestamp,
        }


@dataclass
class BootstrapValidationResult:
    passed: bool = False
    ontology_coherence: bool = False
    no_invalid_cycles: bool = False
    belief_consistency: bool = False
    world_model_integrity: bool = False
    minimum_coverage: bool = False
    understanding_correctness: bool = False
    source_quality: bool = False
    acquisition: Optional[Dict[str, Any]] = None
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "passed": self.passed,
            "ontology_coherence": self.ontology_coherence,
            "no_invalid_cycles": self.no_invalid_cycles,
            "belief_consistency": self.belief_consistency,
            "world_model_integrity": self.world_model_integrity,
            "minimum_coverage": self.minimum_coverage,
            "understanding_correctness": self.understanding_correctness,
            "source_quality": self.source_quality,
            "acquisition": self.acquisition,
            "errors": self.errors,
            "warnings": self.warnings,
            "timestamp": self.timestamp,
        }

