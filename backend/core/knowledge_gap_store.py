"""Knowledge Gap Store (persistent).

When the system identifies missing information it must NOT create a
concept in the Knowledge Graph. It registers a persistent Knowledge Gap:

    Knowledge Gap { topic, related_to, status: waiting_for_evidence,
                    priority: low|medium|high }

The Knowledge Acquisition Engine uses these gaps while analyzing new
documents to verify whether they can be addressed (gap -> evidence).

Invariant: the query path is consultative only; it can generate gaps,
never concepts or relations.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon.knowledge_gap")

GAP_WAITING = "waiting_for_evidence"
GAP_ADDRESSED = "addressed"
GAP_CANCELLED = "cancelled"

DEFAULT_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GAP_FILE_NAME = "knowledge_gaps.json"


@dataclass
class KnowledgeGap:
    topic: str
    gap_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    related_to: str = ""
    status: str = GAP_WAITING
    priority: str = "medium"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_query: str = ""
    evidence_hits: int = 0
    query_count: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "topic": self.topic,
            "related_to": self.related_to,
            "status": self.status,
            "priority": self.priority,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_query": self.last_query[:120],
            "evidence_hits": self.evidence_hits,
            "query_count": self.query_count,
        }


def _priority_for_topic(topic: str, related_to: Optional[str]) -> str:
    t = (topic or "").lower()
    if related_to:
        return "high"
    if len(t) <= 4:
        return "high"
    if len(t) <= 12:
        return "medium"
    return "low"


class KnowledgeGapStore:
    """Persistent store of unresolved knowledge gaps."""

    def __init__(self, data_dir: Optional[str] = None,
                 file_name: str = GAP_FILE_NAME):
        self._data_dir = os.path.abspath(data_dir or DEFAULT_DATA_DIR)
        self._file = os.path.join(self._data_dir, file_name)
        self._gaps: Dict[str, KnowledgeGap] = {}
        self._load()

    # ── Persistence ──

    def _load(self) -> None:
        if not os.path.exists(self._file):
            return
        try:
            with open(self._file, "r", encoding="utf-8") as f:
                raw = json.load(f)
            for item in raw:
                gap = KnowledgeGap(
                    gap_id=item.get("gap_id", uuid.uuid4().hex[:12]),
                    topic=item.get("topic", ""),
                    related_to=item.get("related_to", ""),
                    status=item.get("status", GAP_WAITING),
                    priority=item.get("priority", "medium"),
                    created_at=item.get("created_at", time.time()),
                    updated_at=item.get("updated_at", time.time()),
                    last_query=item.get("last_query", ""),
                    evidence_hits=item.get("evidence_hits", 0),
                    query_count=item.get("query_count", 1),
                )
                if gap.topic:
                    self._gaps[gap.gap_id] = gap
        except Exception:
            log.exception("KnowledgeGapStore: load failed")

    def save(self) -> None:
        try:
            os.makedirs(self._data_dir, exist_ok=True)
            with open(self._file, "w", encoding="utf-8") as f:
                json.dump([g.to_dict() for g in self._gaps.values()],
                          f, ensure_ascii=False, indent=2)
        except Exception:
            log.exception("KnowledgeGapStore: save failed")

    # ── Registration (query path) ──

    def register(self, topic: str, related_to: Optional[str] = None,
                 query: str = "", priority: Optional[str] = None) -> Optional[KnowledgeGap]:
        """Register a knowledge gap for an unresolved topic. Read-only for
        the Knowledge Graph: never creates concepts or relations."""
        topic = (topic or "").strip()
        if not topic or topic.lower() in _NON_GAP_TOPICS:
            return None
        existing = self.find_by_topic(topic)
        if existing is not None:
            existing.query_count += 1
            existing.updated_at = time.time()
            if query:
                existing.last_query = query
            if priority and existing.priority != priority:
                existing.priority = priority
            self.save()
            return existing
        gap = KnowledgeGap(
            topic=topic[:120],
            related_to=(related_to or "")[:120],
            priority=priority or _priority_for_topic(topic, related_to),
            last_query=(query or "")[:120],
        )
        self._gaps[gap.gap_id] = gap
        self.save()
        return gap

    def find_by_topic(self, topic: str) -> Optional[KnowledgeGap]:
        t = (topic or "").strip().lower()
        for gap in self._gaps.values():
            if gap.topic.lower() == t:
                return gap
        return None

    # ── Addressing (acquisition path) ──

    def mark_addressed(self, topic: str, evidence_source: str = "") -> Optional[KnowledgeGap]:
        """Called by the Knowledge Acquisition Engine after consolidating
        documentary evidence related to the gap topic."""
        gap = self.find_by_topic(topic)
        if gap is None:
            return None
        gap.status = GAP_ADDRESSED
        gap.evidence_hits += 1
        gap.updated_at = time.time()
        self.save()
        return gap

    def match_document(self, text: str, related_to: str = "",
                       min_tokens: int = 2) -> List[KnowledgeGap]:
        """Return waiting gaps whose topic appears in a document text
        (used during document analysis by the acquisition path)."""
        t = (text or "").lower()
        hits: List[KnowledgeGap] = []
        for gap in self._gaps.values():
            if gap.status != GAP_WAITING:
                continue
            topic_l = gap.topic.lower().strip()
            tokens = [tok for tok in topic_l.split() if len(tok) > 2]
            whole_match = topic_l in t and len(topic_l) > 2
            token_match = (len(tokens) >= min_tokens
                           and all(tok in t for tok in tokens))
            if not (whole_match or token_match):
                continue
            hits.append(gap)
        if related_to:
            rl = related_to.lower()
            hits = [g for g in hits if not g.related_to or g.related_to.lower() == rl]
        return hits[:10]

    # ── Introspection ──

    def stats(self) -> Dict[str, Any]:
        by_status: Dict[str, int] = {}
        by_priority: Dict[str, int] = {}
        for gap in self._gaps.values():
            by_status[gap.status] = by_status.get(gap.status, 0) + 1
            by_priority[gap.priority] = by_priority.get(gap.priority, 0) + 1
        return {
            "total_gaps": len(self._gaps),
            "by_status": by_status,
            "by_priority": by_priority,
        }

    def waiting(self, limit: int = 50) -> List[KnowledgeGap]:
        return [g for g in self._gaps.values()
                if g.status == GAP_WAITING][:limit]

    def list_all(self) -> List[Dict[str, Any]]:
        return [g.to_dict() for g in
                sorted(self._gaps.values(), key=lambda g: g.updated_at, reverse=True)]


_NON_GAP_TOPICS = {
    "il", "lo", "la", "di", "in", "e", "a", "per",
    "cosa", "come", "che", "what", "which", "how",
}
