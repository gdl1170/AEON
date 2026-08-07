from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class BeliefStatus(Enum):
    HYPOTHESIS = "hypothesis"
    CANDIDATE = "candidate"
    SUPPORTED = "supported"
    UNCERTAIN = "uncertain"
    REJECTED = "rejected"
    OBSOLETE = "obsolete"


@dataclass
class EvidenceSource:
    source_id: str
    source_type: str
    reliability: float = 0.5
    timestamp: float = field(default_factory=time.time)
    content: str = ""


@dataclass
class RevisionEntry:
    timestamp: float = field(default_factory=time.time)
    old_confidence: float = 0.0
    new_confidence: float = 0.0
    old_status: str = ""
    new_status: str = ""
    reason: str = ""


@dataclass
class BeliefObject:
    belief_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    content: str = ""
    confidence: float = 0.5
    importance: float = 0.5
    status: BeliefStatus = BeliefStatus.HYPOTHESIS
    related_objects: list[str] = field(default_factory=list)
    evidence_sources: list[EvidenceSource] = field(default_factory=list)
    supporting_objects: list[str] = field(default_factory=list)
    contradicting_objects: list[str] = field(default_factory=list)
    creation_time: float = field(default_factory=time.time)
    updated_time: float = field(default_factory=time.time)
    revision_history: list[RevisionEntry] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "belief_id": self.belief_id,
            "content": self.content,
            "confidence": self.confidence,
            "importance": self.importance,
            "status": self.status.value,
            "related_objects": self.related_objects,
            "evidence_sources": [
                {
                    "source_id": s.source_id,
                    "source_type": s.source_type,
                    "reliability": s.reliability,
                    "timestamp": s.timestamp,
                    "content": s.content,
                }
                for s in self.evidence_sources
            ],
            "supporting_objects": self.supporting_objects,
            "contradicting_objects": self.contradicting_objects,
            "creation_time": self.creation_time,
            "updated_time": self.updated_time,
            "revision_history": [
                {
                    "timestamp": r.timestamp,
                    "old_confidence": r.old_confidence,
                    "new_confidence": r.new_confidence,
                    "old_status": r.old_status,
                    "new_status": r.new_status,
                    "reason": r.reason,
                }
                for r in self.revision_history
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> BeliefObject:
        obj = cls(
            belief_id=data.get("belief_id", uuid.uuid4().hex[:12]),
            content=data.get("content", ""),
            confidence=data.get("confidence", 0.5),
            importance=data.get("importance", 0.5),
            status=BeliefStatus(data.get("status", "hypothesis")),
            related_objects=data.get("related_objects", []),
            supporting_objects=data.get("supporting_objects", []),
            contradicting_objects=data.get("contradicting_objects", []),
            creation_time=data.get("creation_time", time.time()),
            updated_time=data.get("updated_time", time.time()),
        )
        for es in data.get("evidence_sources", []):
            obj.evidence_sources.append(EvidenceSource(
                source_id=es["source_id"],
                source_type=es.get("source_type", ""),
                reliability=es.get("reliability", 0.5),
                timestamp=es.get("timestamp", time.time()),
                content=es.get("content", ""),
            ))
        for rh in data.get("revision_history", []):
            obj.revision_history.append(RevisionEntry(
                timestamp=rh.get("timestamp", time.time()),
                old_confidence=rh.get("old_confidence", 0.0),
                new_confidence=rh.get("new_confidence", 0.0),
                old_status=rh.get("old_status", ""),
                new_status=rh.get("new_status", ""),
                reason=rh.get("reason", ""),
            ))
        return obj
