from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error
from core.knowledge_levels import consolidation_state


@dataclass
class SubtopicCoverage:
    domain: str
    subtopic: str
    coverage_pct: float = 0.0
    sources_count: int = 0
    best_confidence: float = 0.0
    state: str = "emergente"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "subtopic": self.subtopic,
            "coverage_pct": self.coverage_pct,
            "sources_count": self.sources_count,
            "best_confidence": round(float(self.best_confidence), 4),
            "state": self.state,
        }


class KnowledgeCoverageService:
    """Per-subtopic coverage percentages for a domain (spec v6.0 section 12).

    Coverage of a subtopic is derived from real stored evidence only:
    semantic memory items, knowledge graph nodes and formed concepts that
    mention the subtopic.
    """

    def __init__(self, domain_service=None, memory=None,
                 knowledge_graph=None, concept_formation=None) -> None:
        self._domain_service = domain_service
        self._memory = memory
        self._kg = knowledge_graph
        self._concepts = concept_formation
        if domain_service is not None:
            self._memory = getattr(domain_service, "_memory", None)
            self._kg = getattr(domain_service, "_kg", None)
            self._concepts = getattr(domain_service, "_concepts", None)

    def coverage(self, domain: str, profile=None,
                 subtopics: Optional[List[str]] = None) -> Dict[str, Any]:
        """Coverage per subtopic + overall known/missing percentages."""
        if profile is None and self._domain_service is not None:
            try:
                profile = self._domain_service.search_domain(domain)
            except Exception:
                profile = None

        topics = subtopics or self._default_subtopics(profile)
        items: List[SubtopicCoverage] = []
        for topic in topics:
            if not topic or topic.strip().lower() == domain.strip().lower():
                continue
            items.append(self._topic_coverage(domain, topic))

        items.sort(key=lambda c: c.coverage_pct, reverse=True)
        known = round(float(sum(c.coverage_pct for c in items)) / len(items), 1) \
            if items else 0.0
        return {
            "domain": domain,
            "known": known,
            "missing": round(100.0 - known, 1),
            "subtopics": [c.to_dict() for c in items],
        }

    # ── internals ──

    def _default_subtopics(self, profile) -> List[str]:
        topics: List[str] = []
        if profile is not None:
            topics.extend(getattr(profile, "related_concepts", None) or [])
            topics.extend(getattr(profile, "concepts", None) or [])
        if self._kg is not None and profile is not None:
            try:
                for node in self._kg.nodes.values():
                    if node.label not in topics:
                        topics.append(node.label)
            except Exception as exc:
                log_silent_error("knowledge_coverage", "internal", exc=exc)
        return list(dict.fromkeys(t for t in topics if t))[:20]

    def _topic_coverage(self, domain: str, topic: str) -> SubtopicCoverage:
        topic_l = topic.strip().lower()
        matches: List[float] = []

        if self._memory is not None:
            try:
                stores = []
                if hasattr(self._memory, "consolidated") and self._memory.consolidated:
                    stores.extend(self._memory.consolidated.get_all())
                if hasattr(self._memory, "ephemeral") and self._memory.ephemeral:
                    stores.extend(self._memory.ephemeral.get_all())
                for item in stores:
                    content = (getattr(item, "content", "") or "").lower()
                    if topic_l in content:
                        matches.append(float(getattr(item, "confidence", 0.5)))
            except Exception as exc:
                log_silent_error("knowledge_coverage", "internal", exc=exc)

        if self._kg is not None:
            try:
                for node in self._kg.nodes.values():
                    label = (getattr(node, "label", "") or "").lower()
                    if topic_l in label:
                        matches.append(float(getattr(node, "confidence", 0.5)))
            except Exception as exc:
                log_silent_error("knowledge_coverage", "internal", exc=exc)

        if self._concepts is not None:
            try:
                for c in self._concepts.concepts.values():
                    label = (c.linguistic_name or c.label or "").lower()
                    if topic_l in label or self._similar_tokens(topic_l, label):
                        matches.append(float(c.confidence))
            except Exception as exc:
                log_silent_error("knowledge_coverage", "internal", exc=exc)

        if not matches:
            return SubtopicCoverage(domain=domain, subtopic=topic)

        best = max(matches)
        n = len(matches)
        pct = round(min(100.0, 40.0 + 30.0 * best + 5.0 * min(n, 6)), 1)
        return SubtopicCoverage(
            domain=domain,
            subtopic=topic,
            coverage_pct=pct,
            sources_count=n,
            best_confidence=best,
            state=consolidation_state(best, access_count=n),
        )

    @staticmethod
    def _similar_tokens(domain_l: str, content_l: str) -> bool:
        if not content_l or len(domain_l) < 3:
            return False
        tokens = re.findall(r"[a-zà-ÿ]{4,}", content_l)
        domain_words = re.findall(r"[a-zà-ÿ]{4,}", domain_l)
        if not domain_words:
            return False
        return any(w in tokens for w in domain_words)
