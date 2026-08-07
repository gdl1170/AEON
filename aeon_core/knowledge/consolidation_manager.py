from __future__ import annotations
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional
from ..models.memory import Memory, MemoryLevel
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from .knowledge_models import KnowledgeSourceExperience, ProcessingStatus, SourceMetadata


class KnowledgeLevel(Enum):
    UNKNOWN = "unknown"
    REFERENCED = "referenced"
    EXTRACTED = "extracted"
    PARTIALLY_PROCESSED = "partially_processed"
    STRUCTURED = "structured"
    VALIDATED = "validated"
    CONSOLIDATED = "consolidated"


@dataclass
class SourceRecord:
    source_id: str = ""
    filename: str = ""
    origin: str = ""
    reliability: float = 0.5
    knowledge_level: KnowledgeLevel = KnowledgeLevel.UNKNOWN
    fragments_processed: int = 0
    concepts_created: int = 0
    last_accessed: float = field(default_factory=time.time)
    access_count: int = 0

    def touch(self):
        self.access_count += 1
        self.last_accessed = time.time()

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "filename": self.filename,
            "origin": self.origin[:50] if self.origin else "",
            "reliability": self.reliability,
            "knowledge_level": self.knowledge_level.value,
            "fragments_processed": self.fragments_processed,
            "concepts_created": self.concepts_created,
            "access_count": self.access_count,
        }


class ConsolidationManager:

    def __init__(self):
        self.sources: dict[str, SourceRecord] = {}
        self.max_sources: int = 500
        self.promotion_confidence_threshold: float = 0.6
        self.promotion_access_threshold: int = 3

    def register_source(self, source: KnowledgeSourceExperience) -> SourceRecord:
        record = SourceRecord(
            source_id=source.metadata.source_id,
            filename=source.metadata.filename,
            origin=source.metadata.origin,
            reliability=source.metadata.reliability,
            knowledge_level=KnowledgeLevel.REFERENCED,
        )
        self.sources[record.source_id] = record
        if len(self.sources) > self.max_sources:
            oldest = min(self.sources.keys(), key=lambda k: self.sources[k].last_accessed)
            del self.sources[oldest]
        return record

    def update_level(self, source_id: str, level: KnowledgeLevel):
        record = self.sources.get(source_id)
        if record:
            record.knowledge_level = level
            record.touch()

    def update_concept_count(self, source_id: str, count: int):
        record = self.sources.get(source_id)
        if record:
            record.concepts_created = count
            record.touch()

    def knowledge_level(self, source_id: str) -> KnowledgeLevel:
        record = self.sources.get(source_id)
        if not record:
            return KnowledgeLevel.UNKNOWN
        return record.knowledge_level

    def get_source(self, source_id: str) -> Optional[SourceRecord]:
        record = self.sources.get(source_id)
        if record:
            record.touch()
        return record

    def promote(self, source_id: str, confidence: float):
        record = self.sources.get(source_id)
        if not record:
            return
        if record.knowledge_level == KnowledgeLevel.REFERENCED and confidence > 0.4:
            record.knowledge_level = KnowledgeLevel.PARTIALLY_PROCESSED
        elif record.knowledge_level == KnowledgeLevel.PARTIALLY_PROCESSED and confidence > 0.6:
            record.knowledge_level = KnowledgeLevel.STRUCTURED
        elif record.knowledge_level == KnowledgeLevel.STRUCTURED and confidence > 0.7:
            record.knowledge_level = KnowledgeLevel.VALIDATED
        elif record.knowledge_level == KnowledgeLevel.VALIDATED and confidence > 0.8:
            record.knowledge_level = KnowledgeLevel.CONSOLIDATED
        record.touch()

    def source_stats(self) -> dict:
        level_counts = {}
        for record in self.sources.values():
            lv = record.knowledge_level.value
            level_counts[lv] = level_counts.get(lv, 0) + 1
        return {
            "total_sources": len(self.sources),
            "by_level": level_counts,
            "average_reliability": sum(s.reliability for s in self.sources.values()) / max(len(self.sources), 1),
        }

    def to_dict(self) -> dict:
        return {
            "sources": {sid: rec.to_dict() for sid, rec in self.sources.items()},
        }
