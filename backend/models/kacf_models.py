from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


class KnowledgePhase(str, Enum):
    ACQUIRED = "acquired"
    ANALYZED = "analyzed"
    CONCEPTUALIZED = "conceptualized"
    ONTOLOGIZED = "ontologized"
    VALIDATED = "validated"
    CONSOLIDATED = "consolidated"
    INTEGRATED = "integrated"
    EXPERIENCED = "experienced"
    REFLECTED = "reflected"
    FORGOTTEN = "forgotten"
    LEARNED = "learned"
    CAPABILITIZED = "integrated"  # deprecated alias — capability building is phase of INTEGRATED


class ValidationStatus(str, Enum):
    KNOWN = "known"
    HYPOTHESIS = "hypothesis"
    UNVERIFIED = "unverified"
    DEPRECATED = "deprecated"
    CONTRADICTED = "contradicted"


class SourceType(str, Enum):
    DOCUMENT = "document"
    STRUCTURED = "structured"
    ENTERPRISE = "enterprise"
    WEB = "web"
    EXPERIENCE = "experience"
    SIMULATION = "simulation"
    USER_INTERACTION = "user_interaction"
    INTERNAL = "internal"


@dataclass
class KACFSource:
    source_id: str
    source_type: SourceType
    original_location: str
    author: str = ""
    date: float = 0.0
    version: str = ""
    reliability: float = 0.5
    quality_score: float = 0.5
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class KACFSemanticEntity:
    name: str
    entity_type: str
    confidence: float = 0.5
    mentions: List[str] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class KACFConcept:
    concept_id: str
    label: str
    definition: str = ""
    abstraction_level: float = 0.5
    context: str = ""
    confidence: float = 0.5
    sources: List[str] = field(default_factory=list)
    embedding: Optional[np.ndarray] = None
    created_at: float = field(default_factory=time.time)
    access_count: int = 0
    importance: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "concept_id": self.concept_id,
            "label": self.label,
            "definition": self.definition[:100] if self.definition else "",
            "abstraction_level": round(self.abstraction_level, 3),
            "context": self.context[:100] if self.context else "",
            "confidence": round(self.confidence, 3),
            "sources": self.sources[:5],
            "importance": round(self.importance, 3),
            "created_at": self.created_at,
            "access_count": self.access_count,
        }


@dataclass
class KACFRelation:
    relation_id: str
    source_id: str
    target_id: str
    relation_type: str
    weight: float = 0.5
    confidence: float = 0.5
    evidence: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)


class KACFKnowledgeStatus(str, Enum):
    RAW = "raw"
    PATTERN = "pattern"
    CLUSTER = "cluster"
    CONCEPT = "concept"
    RELATION = "relation"
    KNOWLEDGE = "knowledge"


@dataclass
class KACFKnowledgeItem:
    item_id: str
    content: str
    phase: KnowledgePhase = KnowledgePhase.ACQUIRED
    validation_status: ValidationStatus = ValidationStatus.UNVERIFIED
    knowledge_status: KACFKnowledgeStatus = KACFKnowledgeStatus.RAW
    source: Optional[KACFSource] = None
    embedding: Optional[np.ndarray] = None
    confidence: float = 0.5
    importance: float = 0.0
    frequency: int = 0
    utility: float = 0.0
    entities: List[KACFSemanticEntity] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)
    relations: List[KACFRelation] = field(default_factory=list)
    patterns: List[str] = field(default_factory=list)
    clusters: List[str] = field(default_factory=list)
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_access: float = field(default_factory=time.time)
    access_count: int = 0
    decay_score: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "item_id": self.item_id,
            "content": self.content[:100],
            "phase": self.phase.value,
            "validation_status": self.validation_status.value,
            "knowledge_status": self.knowledge_status.value,
            "confidence": round(self.confidence, 3),
            "importance": round(self.importance, 3),
            "frequency": self.frequency,
            "utility": round(self.utility, 3),
            "entity_count": len(self.entities),
            "concept_count": len(self.concepts),
            "relation_count": len(self.relations),
            "pattern_count": len(self.patterns),
            "cluster_count": len(self.clusters),
            "decay_score": round(self.decay_score, 3),
            "access_count": self.access_count,
            "created_at": self.created_at,
        }


@dataclass
class KACFExperienceRecord:
    experience_id: str
    question: str
    context: str
    response: str
    outcome: float
    feedback: Optional[float] = None
    confidence_before: float = 0.5
    confidence_after: float = 0.5
    timestamp: float = field(default_factory=time.time)
    learning_effect: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "experience_id": self.experience_id[:8],
            "question": self.question[:80],
            "outcome": round(self.outcome, 3),
            "feedback": round(self.feedback, 3) if self.feedback is not None else None,
            "confidence_delta": round(self.confidence_after - self.confidence_before, 3),
            "learning_effect": round(self.learning_effect, 3),
        }


@dataclass
class KACFReflectionReport:
    timestamp: float = field(default_factory=time.time)
    inconsistencies: List[Dict] = field(default_factory=list)
    duplicates: List[Dict] = field(default_factory=list)
    gaps: List[Dict] = field(default_factory=list)
    new_connections: List[Dict] = field(default_factory=list)
    structural_improvements: List[Dict] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp,
            "inconsistencies": len(self.inconsistencies),
            "duplicates": len(self.duplicates),
            "gaps": len(self.gaps),
            "new_connections": len(self.new_connections),
            "structural_improvements": len(self.structural_improvements),
        }


@dataclass
class KACFCapabilityProposal:
    proposal_id: str
    capability_type: str
    name: str
    description: str
    justification: str
    priority: float = 0.5
    evidence: List[str] = field(default_factory=list)
    estimated_cost: float = 0.3
    created_at: float = field(default_factory=time.time)
    implemented: bool = False

    def to_dict(self) -> Dict:
        return {
            "proposal_id": self.proposal_id[:8],
            "capability_type": self.capability_type,
            "name": self.name,
            "description": self.description[:80],
            "priority": round(self.priority, 3),
            "implemented": self.implemented,
        }


@dataclass
class KACFQualityMetrics:
    knowledge_coverage: float = 0.0
    source_quality: float = 0.0
    ontological_density: float = 0.0
    accuracy: float = 0.0
    coherence: float = 0.0
    learning_rate: float = 0.0
    forgetting_rate: float = 0.0
    emergent_capabilities: int = 0
    total_concepts: int = 0
    total_relations: int = 0
    total_items: int = 0
    validated_ratio: float = 0.0
    consolidated_ratio: float = 0.0
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "knowledge_coverage": round(float(self.knowledge_coverage), 4),
            "source_quality": round(float(self.source_quality), 4),
            "ontological_density": round(float(self.ontological_density), 4),
            "accuracy": round(float(self.accuracy), 4),
            "coherence": round(float(self.coherence), 4),
            "learning_rate": round(float(self.learning_rate), 4),
            "forgetting_rate": round(float(self.forgetting_rate), 4),
            "emergent_capabilities": int(self.emergent_capabilities),
            "total_concepts": int(self.total_concepts),
            "total_relations": int(self.total_relations),
            "total_items": int(self.total_items),
            "validated_ratio": round(float(self.validated_ratio), 4),
            "consolidated_ratio": round(float(self.consolidated_ratio), 4),
        }


@dataclass
class KACFPipelineMetrics:
    total_items_acquired: int = 0
    total_items_analyzed: int = 0
    total_concepts_formed: int = 0
    total_relations_created: int = 0
    total_validated: int = 0
    total_consolidated: int = 0
    total_integrated: int = 0
    total_experiences: int = 0
    total_reflections: int = 0
    total_forgotten: int = 0
    total_learned: int = 0
    total_capabilities_proposed: int = 0
    pipeline_cycles: int = 0
    avg_confidence: float = 0.0
    avg_importance: float = 0.0
    knowledge_coverage: float = 0.0
    ontological_density: float = 0.0
    learning_rate: float = 0.0
    forgetting_rate: float = 0.0
    last_cycle_time: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "total_items_acquired": int(self.total_items_acquired),
            "total_items_analyzed": int(self.total_items_analyzed),
            "total_concepts_formed": int(self.total_concepts_formed),
            "total_relations_created": int(self.total_relations_created),
            "total_validated": int(self.total_validated),
            "total_consolidated": int(self.total_consolidated),
            "total_integrated": int(self.total_integrated),
            "total_experiences": int(self.total_experiences),
            "total_reflections": int(self.total_reflections),
            "total_forgotten": int(self.total_forgotten),
            "total_learned": int(self.total_learned),
            "total_capabilities_proposed": int(self.total_capabilities_proposed),
            "pipeline_cycles": int(self.pipeline_cycles),
            "avg_confidence": round(float(self.avg_confidence), 4),
            "avg_importance": round(float(self.avg_importance), 4),
            "knowledge_coverage": round(float(self.knowledge_coverage), 4),
            "ontological_density": round(float(self.ontological_density), 4),
            "learning_rate": round(float(self.learning_rate), 4),
            "forgetting_rate": round(float(self.forgetting_rate), 4),
        }


KACF_PHASE_NAMES = {
    KnowledgePhase.ACQUIRED: "Acquisizione",
    KnowledgePhase.ANALYZED: "Analisi Semantica",
    KnowledgePhase.CONCEPTUALIZED: "Costruzione Concettuale",
    KnowledgePhase.ONTOLOGIZED: "Costruzione Ontologica",
    KnowledgePhase.VALIDATED: "Validazione",
    KnowledgePhase.CONSOLIDATED: "Consolidamento",
    KnowledgePhase.INTEGRATED: "Integrazione Cognitiva",
    KnowledgePhase.EXPERIENCED: "Esperienza",
    KnowledgePhase.REFLECTED: "Riflessione",
    KnowledgePhase.FORGOTTEN: "Dimenticanza Attiva",
    KnowledgePhase.LEARNED: "Apprendimento dall'Esperienza",
    KnowledgePhase.CAPABILITIZED: "Costruzione di Capacità",
}
