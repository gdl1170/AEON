"""Concept Workspace.

An intermediate cognitive space between memory and response: active
concepts, their relations and co-occurrence patterns build a "thought draft"
that separates stored knowledge from the ability to formulate new knowledge.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List

from core.error_handling import log_silent_error

log = logging.getLogger(__name__)


class ConceptWorkspace:
    def __init__(self, concept_fn=None, relation_fn=None):
        self.concept_fn = concept_fn
        self.relation_fn = relation_fn
        self.active_concepts: List[Dict[str, Any]] = []
        self.relations: List[Dict[str, Any]] = []
        self.patterns: List[Dict[str, Any]] = []
        self.drafts: List[Dict[str, Any]] = []
        self.max_active = 12

    def activate(self, concepts: List[str], memory_evidence=None) -> None:
        active = []
        for i, concept in enumerate(concepts[: self.max_active]):
            score = 1.0 - (i / max(1, len(concepts))) * 0.3
            active.append({"concept": concept, "salience": round(score, 3)})
        self.active_concepts = active
        if memory_evidence:
            self._extract_patterns(memory_evidence)

    def _extract_patterns(self, evidence: List[Dict[str, Any]]) -> None:
        pairs: Dict[tuple, int] = {}
        for entry in evidence:
            tokens = [
                t for t in (entry.get("content", "") or "").lower().split()
                if len(t) > 3
            ]
            for j in range(len(tokens) - 1):
                key = (tokens[j], tokens[j + 1])
                pairs[key] = pairs.get(key, 0) + 1
        self.patterns = [
            {"pair": [a, b], "count": count}
            for (a, b), count in sorted(pairs.items(), key=lambda x: -x[1])[:10]
        ]

    def relate(self, concepts: List[str]) -> None:
        self.relations = []
        if self.relation_fn is not None:
            try:
                self.relations = self.relation_fn(concepts)
                return
            except Exception as exc:
                log_silent_error("workspace", "internal", exc=exc)
        for i in range(len(concepts) - 1):
            self.relations.append(
                {
                    "source": concepts[i],
                    "target": concepts[i + 1],
                    "type": "coactivated",
                    "strength": round(0.6, 2),
                }
            )

    def construct(self, query: str, concepts: List[str],
                  evidence: List[Dict[str, Any]]) -> Dict[str, Any]:
        self.activate(concepts, evidence)
        self.relate(concepts)
        draft = {
            "query": query,
            "concepts": [c["concept"] for c in self.active_concepts],
            "relations": self.relations,
            "patterns": self.patterns,
            "evidence_count": len(evidence),
        }
        self.drafts.append({"draft": draft, "time": time.time()})
        if len(self.drafts) > 30:
            self.drafts = self.drafts[-30:]
        return draft

    def get_state(self) -> dict:
        return {
            "active_concepts": self.active_concepts,
            "relations": self.relations,
            "patterns": self.patterns,
            "recent_drafts": self.drafts[-5:],
        }
