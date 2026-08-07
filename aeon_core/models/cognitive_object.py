from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


class ObjectType(Enum):
    CONCEPT = "concept"
    FACT = "fact"
    RULE = "rule"
    HYPOTHESIS = "hypothesis"
    DEDUCTION = "deduction"
    EXPERIENCE = "experience"
    ABSTRACTION = "abstraction"
    GOAL = "goal"
    QUESTION = "question"
    OBSERVATION = "observation"


class RelationType(Enum):
    IS_A = "is_a"
    HAS_PROPERTY = "has_property"
    PART_OF = "part_of"
    CAUSES = "causes"
    RELATED_TO = "related_to"
    OPPOSES = "opposes"
    DERIVED_FROM = "derived_from"
    ENABLES = "enabled_by"
    SEQUENCE = "sequence"
    CONTRADICTS = "contradicts"


@dataclass
class SourceInfo:
    source_id: str
    source_type: str
    timestamp: float = field(default_factory=time.time)
    reliability: float = 0.5


@dataclass
class Relation:
    target_id: str
    relation_type: RelationType
    weight: float = 1.0
    confidence: float = 0.5
    created: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "target_id": self.target_id,
            "relation_type": self.relation_type.value,
            "weight": self.weight,
            "confidence": self.confidence,
            "created": self.created,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Relation:
        return cls(
            target_id=data["target_id"],
            relation_type=RelationType(data["relation_type"]),
            weight=data.get("weight", 1.0),
            confidence=data.get("confidence", 0.5),
            created=data.get("created", time.time()),
        )


@dataclass
class CognitiveObject:
    object_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    object_type: ObjectType = ObjectType.CONCEPT
    label: str = ""
    vector: Optional[list[float]] = None
    properties: dict = field(default_factory=dict)
    relations: list[Relation] = field(default_factory=list)
    confidence: float = 0.5
    importance: float = 0.5
    access_count: int = 0
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    source: Optional[SourceInfo] = None
    embedding_hash: Optional[str] = None
    knowledge_level: str = "unknown"
    domain: str = "general"
    understanding_level: int = 0
    explanation_level: float = 0.0
    prediction_level: float = 0.0
    causal_level: float = 0.0
    transfer_level: float = 0.0
    reality_status: str = "fact"

    def add_relation(self, target_id: str, relation_type: RelationType, weight: float = 1.0, confidence: float = 0.5):
        self.relations.append(
            Relation(target_id=target_id, relation_type=relation_type, weight=weight, confidence=confidence)
        )
        self.updated = time.time()

    def get_relations(self, relation_type: Optional[RelationType] = None) -> list[Relation]:
        if relation_type is None:
            return self.relations
        return [r for r in self.relations if r.relation_type == relation_type]

    def similarity(self, other: CognitiveObject) -> float:
        if self.vector is not None and other.vector is not None and len(self.vector) == len(other.vector):
            dot = sum(a * b for a, b in zip(self.vector, other.vector))
            n1 = sum(a * a for a in self.vector) ** 0.5
            n2 = sum(b * b for b in other.vector) ** 0.5
            if n1 > 0 and n2 > 0:
                return dot / (n1 * n2)
        return 0.0

    def to_dict(self) -> dict:
        return {
            "object_id": self.object_id,
            "object_type": self.object_type.value,
            "label": self.label,
            "vector": self.vector,
            "properties": self.properties,
            "relations": [r.to_dict() for r in self.relations],
            "confidence": self.confidence,
            "importance": self.importance,
            "access_count": self.access_count,
            "created": self.created,
            "updated": self.updated,
            "source": {
                "source_id": self.source.source_id,
                "source_type": self.source.source_type,
                "timestamp": self.source.timestamp,
                "reliability": self.source.reliability,
            } if self.source else None,
            "embedding_hash": self.embedding_hash,
            "knowledge_level": self.knowledge_level,
            "domain": self.domain,
            "understanding_level": self.understanding_level,
            "explanation_level": self.explanation_level,
            "prediction_level": self.prediction_level,
            "causal_level": self.causal_level,
            "transfer_level": self.transfer_level,
            "reality_status": self.reality_status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CognitiveObject:
        obj = cls(
            object_id=data.get("object_id", uuid.uuid4().hex[:12]),
            object_type=ObjectType(data.get("object_type", "concept")),
            label=data.get("label", ""),
            vector=data.get("vector"),
            properties=data.get("properties", {}),
            relations=[Relation.from_dict(r) for r in data.get("relations", [])],
            confidence=data.get("confidence", 0.5),
            importance=data.get("importance", 0.5),
            access_count=data.get("access_count", 0),
            created=data.get("created", time.time()),
            updated=data.get("updated", time.time()),
            embedding_hash=data.get("embedding_hash"),
            knowledge_level=data.get("knowledge_level", "unknown"),
            domain=data.get("domain", "general"),
            understanding_level=data.get("understanding_level", 0),
            explanation_level=data.get("explanation_level", 0.0),
            prediction_level=data.get("prediction_level", 0.0),
            causal_level=data.get("causal_level", 0.0),
            transfer_level=data.get("transfer_level", 0.0),
            reality_status=data.get("reality_status", "fact"),
        )
        src = data.get("source")
        if src:
            obj.source = SourceInfo(
                source_id=src["source_id"],
                source_type=src["source_type"],
                timestamp=src.get("timestamp", time.time()),
                reliability=src.get("reliability", 0.5),
            )
        return obj
