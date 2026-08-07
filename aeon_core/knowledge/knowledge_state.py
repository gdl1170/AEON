from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.knowledge_graph import KnowledgeGraph
from ..models.cognitive_state import CognitiveState
from ..models.memory import Memory
from .consolidation_manager import KnowledgeLevel


@dataclass
class KnowledgeProfile:
    total_objects: int = 0
    consolidated: int = 0
    validated: int = 0
    structured: int = 0
    extracted: int = 0
    referenced: int = 0
    unknown: int = 0
    by_domain: dict[str, int] = field(default_factory=dict)
    by_type: dict[str, int] = field(default_factory=dict)

    average_confidence: float = 0.0
    average_importance: float = 0.0
    relation_density: float = 0.0
    sources_count: int = 0

    gaps_count: int = 0
    conflicts_count: int = 0

    def to_dict(self) -> dict:
        return {
            "total_objects": self.total_objects,
            "consolidated": self.consolidated,
            "validated": self.validated,
            "structured": self.structured,
            "extracted": self.extracted,
            "referenced": self.referenced,
            "unknown": self.unknown,
            "by_domain": dict(self.by_domain),
            "by_type": dict(self.by_type),
            "average_confidence": self.average_confidence,
            "average_importance": self.average_importance,
            "relation_density": self.relation_density,
            "sources_count": self.sources_count,
            "gaps_count": self.gaps_count,
            "conflicts_count": self.conflicts_count,
        }


@dataclass
class KnowledgeState:
    timestamp: float = field(default_factory=time.time)
    profile: KnowledgeProfile = field(default_factory=KnowledgeProfile)
    domains: list[str] = field(default_factory=list)
    gaps: list[dict] = field(default_factory=list)
    top_confidence: list[tuple[str, float]] = field(default_factory=list)
    low_confidence: list[tuple[str, float]] = field(default_factory=list)

    def build(self, objects: dict[str, CognitiveObject], graph: KnowledgeGraph,
              state: CognitiveState, memory: Memory, gaps: list[dict]):
        self.timestamp = time.time()
        self.profile = self._compute_profile(objects, state, memory)
        self.gaps = gaps
        self.domains = list(self.profile.by_domain.keys())

        confs = [(o.label, o.confidence) for o in objects.values() if o.label]
        confs.sort(key=lambda x: x[1], reverse=True)
        self.top_confidence = confs[:10]
        self.low_confidence = [c for c in confs if c[1] < 0.3][:10]

    def _compute_profile(self, objects: dict[str, CognitiveObject],
                         state: CognitiveState, memory: Memory) -> KnowledgeProfile:
        profile = KnowledgeProfile()
        profile.total_objects = len(objects)

        level_map = {"consolidated": 0, "validated": 0, "structured": 0,
                     "extracted": 0, "referenced": 0, "unknown": 0}
        domain_counts: dict[str, int] = {}
        type_counts: dict[str, int] = {}

        total_conf = 0.0
        total_imp = 0.0
        total_relations = 0

        for obj in objects.values():
            lv = obj.knowledge_level if obj.knowledge_level in level_map else "unknown"
            level_map[lv] = level_map.get(lv, 0) + 1

            dom = obj.domain or "general"
            domain_counts[dom] = domain_counts.get(dom, 0) + 1

            t = obj.object_type.value
            type_counts[t] = type_counts.get(t, 0) + 1

            total_conf += obj.confidence
            total_imp += obj.importance
            total_relations += len(obj.relations)

        profile.consolidated = level_map.get("consolidated", 0)
        profile.validated = level_map.get("validated", 0)
        profile.structured = level_map.get("structured", 0)
        profile.extracted = level_map.get("extracted", 0)
        profile.referenced = level_map.get("referenced", 0)
        profile.unknown = level_map.get("unknown", 0)
        profile.by_domain = domain_counts
        profile.by_type = type_counts

        n = max(len(objects), 1)
        profile.average_confidence = total_conf / n
        profile.average_importance = total_imp / n
        profile.relation_density = total_relations / n if n > 0 else 0.0

        mem_stats = memory.stats()
        profile.sources_count = sum(mem_stats.values())

        return profile

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "profile": self.profile.to_dict(),
            "domains": self.domains,
            "gaps": self.gaps[:20],
            "top_confidence": self.top_confidence[:5],
            "low_confidence": self.low_confidence[:5],
        }
