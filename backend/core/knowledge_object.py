from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.knowledge_levels import (
    COGNITIVE_LEVEL_CONCEPT,
    COGNITIVE_LEVEL_KNOWLEDGE,
    consolidation_pct,
    consolidation_state,
    level_rank,
)


@dataclass
class KnowledgeObject:
    """Structured record of a learned element (spec v6.0 section 2).

    Every learning produces one of these, never raw text only.
    """

    id: str
    title: str
    category: str = ""
    domain: str = ""
    concepts: List[str] = field(default_factory=list)
    vocabulary: List[str] = field(default_factory=list)
    relations: List[Dict[str, str]] = field(default_factory=list)
    summary: str = ""
    explanation: str = ""
    examples: List[str] = field(default_factory=list)
    confidence: float = 0.0
    consolidation: float = 0.0
    state: str = "emergente"
    level: str = COGNITIVE_LEVEL_CONCEPT
    origin: str = "memoria"
    timestamp: float = field(default_factory=time.time)
    source_documents: List[Dict[str, Any]] = field(default_factory=list)
    version: int = 1
    evolution: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "domain": self.domain,
            "concepts": list(self.concepts),
            "vocabulary": list(self.vocabulary),
            "relations": list(self.relations),
            "summary": self.summary,
            "explanation": self.explanation,
            "examples": list(self.examples),
            "confidence": round(float(self.confidence), 4),
            "consolidation": self.consolidation,
            "state": self.state,
            "level": self.level,
            "origin": self.origin,
            "timestamp": self.timestamp,
            "source_documents": list(self.source_documents),
            "version": self.version,
            "evolution": list(self.evolution),
        }

    def _append_evolution(self, event_type: str, detail: str) -> None:
        self.evolution.append({
            "type": event_type,
            "detail": detail,
            "timestamp": time.time(),
            "version": self.version,
        })
        if len(self.evolution) > 100:
            self.evolution = self.evolution[-100:]

    def integrate(self, other: "KnowledgeObject") -> bool:
        """Confronta → integra → aggiorna → versiona → ricalcola (spec 17).

        Never replaces: merges the incoming object into this one, bumps the
        version and recomputes confidence/consolidation/state.
        Returns True when the incoming object brought something new.
        """
        new_concepts = [c for c in other.concepts if c not in self.concepts]
        new_vocab = [v for v in other.vocabulary if v not in self.vocabulary]
        new_relations = [
            r for r in other.relations
            if r not in self.relations
        ]
        new_docs = [
            d for d in other.source_documents
            if d.get("source") not in {x.get("source") for x in self.source_documents}
        ]
        new_examples = [e for e in other.examples if e not in self.examples]

        if not (new_concepts or new_vocab or new_relations or new_docs or new_examples):
            return False

        self.concepts = sorted(set(self.concepts + new_concepts))
        self.vocabulary = sorted(set(self.vocabulary + new_vocab))
        self.relations = self.relations + new_relations
        self.source_documents = self.source_documents + new_docs
        self.examples = (self.examples + new_examples)[:10]

        if other.explanation and other.explanation not in self.explanation:
            self.explanation = (self.explanation + " " + other.explanation).strip()[:400]
        if other.summary and other.summary not in self.summary:
            self.summary = (self.summary + " " + other.summary).strip()[:400]

        self.version += 1
        self._recompute()
        self._append_evolution(
            "integrazione",
            f"Fusa conoscenza '{other.title}' (v{other.version}): "
            f"+{len(new_concepts)} concetti, +{len(new_relations)} relazioni, "
            f"+{len(new_docs)} documenti",
        )
        return True

    def _recompute(self) -> None:
        """Ricalcola confidenza, consolidamento e stato (spec 17)."""
        if self.confidence <= 0.0:
            self.confidence = min(
                0.95,
                0.35 + 0.05 * len(self.concepts) + 0.05 * len(self.source_documents),
            )
        n_sources = max(1, len(self.source_documents))
        coverage_bonus = min(0.25, 0.05 * n_sources)
        self.confidence = round(min(0.98, self.confidence + coverage_bonus), 4)
        self.consolidation = consolidation_pct(
            self.confidence,
            access_count=len(self.source_documents) + len(self.concepts),
            verified=self.state in ("consolidata", "esperta"),
        )
        self.state = consolidation_state(
            self.confidence,
            access_count=len(self.source_documents),
            verified=self.state in ("consolidata", "esperta"),
        )
        if level_rank(self.level) < level_rank(COGNITIVE_LEVEL_KNOWLEDGE) \
                and len(self.concepts) >= 3 and len(self.relations) >= 2:
            self.level = COGNITIVE_LEVEL_KNOWLEDGE

    def mark_obsolete(self, reason: str = "") -> None:
        self.state = "obsoleta"
        self._append_evolution("obsolescenza", reason or "Conoscenza superata")


class KnowledgeObjectStore:
    """Registry of KnowledgeObjects with conflict-free integration."""

    def __init__(self) -> None:
        self._objects: Dict[str, KnowledgeObject] = {}

    def create(self, **kwargs: Any) -> KnowledgeObject:
        obj = KnowledgeObject(id=kwargs.pop("id", uuid.uuid4().hex[:12]), **kwargs)
        obj.consolidation = consolidation_pct(
            obj.confidence,
            access_count=len(obj.source_documents) + len(obj.concepts),
            verified=obj.state in ("consolidata", "esperta"),
        )
        obj.state = consolidation_state(
            obj.confidence,
            access_count=len(obj.source_documents),
            verified=obj.state in ("consolidata", "esperta"),
        )
        existing = self.get_by_title(obj.title)
        if existing is not None:
            existing.integrate(obj)
            return existing
        obj._recompute()
        self._objects[obj.id] = obj
        return obj

    def get(self, object_id: str) -> Optional[KnowledgeObject]:
        return self._objects.get(object_id)

    def get_by_title(self, title: str) -> Optional[KnowledgeObject]:
        norm = title.strip().lower()
        for obj in self._objects.values():
            if obj.title.strip().lower() == norm:
                return obj
        return None

    def add_or_integrate(self, obj: KnowledgeObject) -> KnowledgeObject:
        existing = self.get_by_title(obj.title)
        if existing is not None:
            existing.integrate(obj)
            return existing
        self._objects[obj.id] = obj
        return obj

    def list(self, domain: Optional[str] = None,
             level: Optional[str] = None,
             state: Optional[str] = None) -> List[KnowledgeObject]:
        out = []
        for obj in self._objects.values():
            if domain and obj.domain != domain:
                continue
            if level and obj.level != level:
                continue
            if state and obj.state != state:
                continue
            out.append(obj)
        return sorted(out, key=lambda o: o.timestamp, reverse=True)

    def search(self, query: str, limit: int = 10) -> List[KnowledgeObject]:
        q = query.strip().lower()
        if not q:
            return []
        scored = []
        for obj in self._objects.values():
            score = 0.0
            if q in obj.title.lower():
                score += 1.0
            if q in obj.domain.lower():
                score += 0.6
            if any(q in c.lower() for c in obj.concepts):
                score += 0.4
            if any(q in v.lower() for v in obj.vocabulary):
                score += 0.2
            if score > 0:
                scored.append((score, obj))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [o for _, o in scored[:limit]]

    def counts(self) -> Dict[str, Any]:
        by_level: Dict[str, int] = {}
        by_state: Dict[str, int] = {}
        for obj in self._objects.values():
            by_level[obj.level] = by_level.get(obj.level, 0) + 1
            by_state[obj.state] = by_state.get(obj.state, 0) + 1
        return {
            "total": len(self._objects),
            "by_level": by_level,
            "by_state": by_state,
        }
