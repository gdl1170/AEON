from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = None


@dataclass
class ReasoningEntry:
    """One reasoning artifact attached to a concept (spec section 4.3).

    Only inference chains belong here (deduction, inference, explanation,
    hypothesis, verification). Retrieval/recall events are conversation
    events and live in EpisodicMemory, not here.
    """

    id: str
    concept: str
    content: str
    kind: str = "deduction"  # deduction | inference | explanation | hypothesis | verification
    confidence: float = 0.5
    source: str = ""
    verified: bool = False
    premises: List[str] = field(default_factory=list)
    rules: List[str] = field(default_factory=list)
    conclusion: str = ""
    sources: List[str] = field(default_factory=list)
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "concept": self.concept,
            "content": self.content,
            "kind": self.kind,
            "confidence": round(self.confidence, 3),
            "source": self.source,
            "verified": self.verified,
            "premises": self.premises,
            "rules": self.rules,
            "conclusion": self.conclusion,
            "sources": self.sources,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class ReasoningMemory:
    """Dedicated memory for deductions, inferences, explanations,
    hypotheses and verifications.

    It preserves the cognitive process per concept and feeds the
    consolidation score ("recalled by the Reasoning Engine").
    """

    def __init__(self, max_entries: int = 500):
        self._entries: Dict[str, ReasoningEntry] = {}
        self.max_entries = max_entries

    # ── Public API ──

    def record(
        self,
        concept: str,
        content: str,
        kind: str = "deduction",
        confidence: float = 0.5,
        source: str = "",
        verified: bool = False,
        premises: Optional[List[str]] = None,
        rules: Optional[List[str]] = None,
        conclusion: str = "",
        sources: Optional[List[str]] = None,
    ) -> ReasoningEntry:
        if not concept or not content:
            raise ValueError("concept and content are required")
        if kind == "recall":
            # Retrieval events are conversation events: they belong to
            # EpisodicMemory, never to ReasoningMemory (architecture:
            # separation of learning and response).
            raise ValueError("kind='recall' is not a reasoning artifact; "
                             "record retrieval in EpisodicMemory")
        now = time.time()
        entry = ReasoningEntry(
            id=uuid.uuid4().hex[:12],
            concept=concept.strip(),
            content=content.strip()[:2000],
            kind=kind,
            confidence=max(0.0, min(1.0, confidence)),
            source=source,
            verified=verified,
            premises=list(premises or []),
            rules=list(rules or []),
            conclusion=(conclusion or "").strip()[:500],
            sources=list(sources or []),
            created_at=now,
            updated_at=now,
        )
        self._entries[entry.id] = entry
        self._trim()
        return entry

    def get(self, concept: str, limit: int = 10) -> List[ReasoningEntry]:
        q = concept.strip().lower()
        out = [
            e for e in self._entries.values()
            if e.concept.lower() == q
            or q in e.concept.lower()
            or e.concept.lower() in q
        ]
        out.sort(key=lambda e: e.updated_at, reverse=True)
        return out[:limit]

    def by_id(self, entry_id: str) -> Optional[ReasoningEntry]:
        return self._entries.get(entry_id)

    def verify(self, entry_id: str) -> bool:
        entry = self._entries.get(entry_id)
        if entry is None:
            return False
        entry.verified = True
        entry.updated_at = time.time()
        return True

    def count(self) -> int:
        return len(self._entries)

    def count_for(self, concept: str) -> int:
        return len(self.get(concept, limit=10**6))

    def all(self) -> List[ReasoningEntry]:
        return list(self._entries.values())

    def stats(self) -> Dict[str, Any]:
        if not self._entries:
            return {"total": 0, "kinds": {}, "verified": 0}
        kinds: Dict[str, int] = {}
        verified = 0
        concepts: Dict[str, int] = {}
        for e in self._entries.values():
            kinds[e.kind] = kinds.get(e.kind, 0) + 1
            if e.verified:
                verified += 1
            concepts[e.concept] = concepts.get(e.concept, 0) + 1
        return {
            "total": len(self._entries),
            "kinds": kinds,
            "verified": verified,
            "concepts": len(concepts),
            "top_concepts": sorted(
                concepts, key=lambda c: concepts[c], reverse=True)[:10],
        }

    # ── Persistence ──

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_entries": self.max_entries,
            "entries": [e.to_dict() for e in self._entries.values()],
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ReasoningMemory":
        memory = cls(max_entries=(data or {}).get("max_entries", 500))
        for ed in (data or {}).get("entries", []):
            entry = ReasoningEntry(
                id=ed.get("id", uuid.uuid4().hex[:12]),
                concept=ed.get("concept", ""),
                content=ed.get("content", ""),
                kind=ed.get("kind", "deduction"),
                confidence=ed.get("confidence", 0.5),
                source=ed.get("source", ""),
                verified=ed.get("verified", False),
                premises=list(ed.get("premises", []) or []),
                rules=list(ed.get("rules", []) or []),
                conclusion=ed.get("conclusion", ""),
                sources=list(ed.get("sources", []) or []),
                created_at=ed.get("created_at", time.time()),
                updated_at=ed.get("updated_at", time.time()),
            )
            if entry.concept and entry.content:
                memory._entries[entry.id] = entry
        return memory

    def _trim(self) -> None:
        if len(self._entries) <= self.max_entries:
            return
        ordered = sorted(self._entries.values(), key=lambda e: e.created_at)
        for entry in ordered[: len(ordered) - self.max_entries]:
            self._entries.pop(entry.id, None)
