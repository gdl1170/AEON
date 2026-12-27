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
from typing import Any, Dict, Iterable, List, Optional, Set

from core.state_artifacts import default_data_dir, write_state_artifact

log = logging.getLogger("aeon.knowledge_gap")

GAP_WAITING = "waiting_for_evidence"
GAP_ADDRESSED = "addressed"
GAP_CANCELLED = "cancelled"

#: Legacy snapshot, kept only for callers/tests that read the name. Resolution no
#: longer goes through it: ``__init__`` calls :func:`default_data_dir` at
#: construction time. An import-time env snapshot is frozen for the whole
#: process, so an isolation harness that rebinds its scope after the first
#: import kept resolving the path that was live at import time -- which is
#: how two apparently isolated experiments ended up sharing one sidecar.
DEFAULT_DATA_DIR = default_data_dir()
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
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self._gaps: Dict[str, KnowledgeGap] = {}
        # gap_id -> (raw topic, normalised topic, tokens). Match is called once
        # per document *per gap* on the acquisition path and once per unit on
        # the trigger path: measured 9,843 calls over 678 gaps in one weak
        # /ask request. Tokenising inside that loop cost 10.2 s of a 14.8 s
        # request; with the cache the Python-level work happens once per gap
        # and only again when the topic string itself changes.
        # gap_id -> (raw topic, normalised topic, tokens). The match runs once
        # per gap per document (678 gaps x 4,911 units on the live state), so
        # the normalisation is cached; a string comparison against the raw
        # topic keeps the cache honest for the mutable KnowledgeGap dataclass.
        self._topic_prep: Dict[str, tuple] = {}
        # (corpus, waiting topics, matching texts) of the last texts_matching_gaps.
        self._corpus_match: tuple = (None, set(), frozenset())
        self._load()

    def _prepare_topic(self, gap: KnowledgeGap):
        """Normalised topic and its significant tokens, longest first.

        Pure computation, kept separate from the cache lookup so the cache seam
        is observable: ``_topic_of`` calls this only on a miss. Longest-first
        ordering is a cost decision only — the token rule is an ``all()``, so
        the order cannot change a decision, it only makes the selective token
        short-circuit first.
        """
        topic_l = (gap.topic or "").lower().strip()
        tokens = tuple(sorted((tok for tok in topic_l.split() if len(tok) > 2),
                              key=len, reverse=True))
        return topic_l, tokens

    def _topic_of(self, gap: KnowledgeGap):
        """``_prepare_topic`` behind a per-gap cache.

        The raw topic is stored next to the result: `KnowledgeGap` is a mutable
        dataclass and callers do assign `gap.topic` directly, so a cheap string
        comparison is what keeps the cache honest without wiring invalidation
        into every mutation site.
        """
        cached = self._topic_prep.get(gap.gap_id)
        if cached is not None and cached[0] == gap.topic:
            return cached[1], cached[2]
        topic_l, tokens = self._prepare_topic(gap)
        self._topic_prep[gap.gap_id] = (gap.topic, topic_l, tokens)
        return topic_l, tokens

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
            write_state_artifact(
                self._file, [g.to_dict() for g in self._gaps.values()],
                ensure_ascii=False, indent=2, artifact="knowledge_gaps.json")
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
        (used during document analysis by the acquisition path).

        Semantics are unchanged from the original linear scan; only the
        normalisation is cached (``_prepare_topic``). Same hit order, same
        10-hit cap, same ``whole_match or token_match`` rule.
        """
        t = (text or "").lower()
        hits: List[KnowledgeGap] = []
        for gap in self._gaps.values():
            if gap.status != GAP_WAITING:
                continue
            topic_l, tokens = self._topic_of(gap)
            if self._matches(topic_l, tokens, t, min_tokens):
                hits.append(gap)
        if related_to:
            rl = related_to.lower()
            hits = [g for g in hits if not g.related_to or g.related_to.lower() == rl]
        return hits[:10]

    def texts_matching_gaps(self, texts: Iterable[str]) -> Set[str]:
        """The texts for which ``match_document`` finds at least one gap.

        Same rule, asked once for a whole corpus. The answer is kept while the
        corpus is unchanged: a new gap is checked only against the texts still
        unmatched, instead of a full gaps x texts scan (4 s per weak /ask on
        4,911 units, 2026-12-22). A gap that stops waiting restarts it.
        """
        corpus = frozenset(str(t or "") for t in texts)
        waiting = {self._topic_of(g) for g in self._gaps.values() if g.status == GAP_WAITING}
        known_corpus, known, matched = self._corpus_match
        if corpus != known_corpus or not known <= waiting:
            known, matched = set(), frozenset()
        new = waiting - known
        if new:
            matched |= {t for t in corpus - matched
                        if any(self._matches(topic, tokens, low, 2)
                               for low in (t.lower(),) for topic, tokens in new)}
        self._corpus_match = (corpus, waiting, matched)
        return set(matched)

    @staticmethod
    def _matches(topic_l: str, tokens, text_l: str, min_tokens: int) -> bool:
        """The original ``whole_match or token_match`` rule, one search cheaper.

        The original test was::

            whole_match = len(topic_l) > 2 and topic_l in text_l
            token_match = len(tokens) >= min_tokens and all(tok in text_l ...)
            return whole_match or token_match

        ``tokens`` are the whitespace-separated words of ``topic_l`` longer than
        two characters, so ``whole_match`` implies ``token_match`` whenever the
        token rule is admissible. The branches are therefore disjoint and the
        whole-topic search — the long one, paid 678 times per document — is only
        needed when ``len(tokens) < min_tokens``.

        Degenerate case preserved: an empty token list with ``min_tokens <= 0``
        makes ``all()`` true, i.e. such a gap matches any document, exactly as
        before.
        """
        if len(tokens) >= min_tokens:
            return all(tok in text_l for tok in tokens)
        return len(topic_l) > 2 and topic_l in text_l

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
