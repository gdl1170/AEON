"""Knowledge facts with per-fact provenance (Problem 1, 3, 5, 7).

Epistemic kinds:
    - FACT:      asserted by a source (observable in documents)
    - INFERENCE: derived from other facts via rules
    - HYPOTHESIS: tentative, low-confidence, never used in answers

Every fact carries its own provenance list (source, url, author, date,
excerpt, version, learned_at), decoupled from the parent node.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

KIND_FACT = "fact"
KIND_INFERENCE = "inference"
KIND_HYPOTHESIS = "hypothesis"

EPISTEMIC_KINDS = (KIND_FACT, KIND_INFERENCE, KIND_HYPOTHESIS)


@dataclass
class Provenance:
    """Complete provenance of a single fact (Problem 5, 7)."""

    source: str = ""
    url: str = ""
    author: str = ""
    date: float = 0.0
    excerpt: str = ""
    document_version: str = ""
    learned_at: float = field(default_factory=time.time)
    source_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "url": self.url,
            "author": self.author,
            "date": self.date,
            "excerpt": self.excerpt,
            "document_version": self.document_version,
            "learned_at": self.learned_at,
            "source_id": self.source_id,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["Provenance"]:
        if not data:
            return None
        return cls(
            source=str(data.get("source", "")),
            url=str(data.get("url", "")),
            author=str(data.get("author", "")),
            date=float(data.get("date", 0.0) or 0.0),
            excerpt=str(data.get("excerpt", "")),
            document_version=str(data.get("document_version", "")),
            learned_at=float(data.get("learned_at", 0.0) or 0.0),
            source_id=str(data.get("source_id", "")),
        )

    def short(self) -> str:
        return self.source or self.url or "sconosciuta"


@dataclass
class KnowledgeFact:
    """A single piece of knowledge about a concept (Problem 3)."""

    content: str
    kind: str = KIND_FACT
    confidence: float = 0.5
    sources: List[Provenance] = field(default_factory=list)
    premises: List[str] = field(default_factory=list)
    rules: List[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        if self.kind not in EPISTEMIC_KINDS:
            self.kind = KIND_FACT
        self.confidence = max(0.0, min(1.0, float(self.confidence)))

    def add_source(self, provenance: Provenance) -> None:
        if provenance and provenance.source:
            self.sources.append(provenance)
            self.updated_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "kind": self.kind,
            "confidence": self.confidence,
            "sources": [p.to_dict() for p in self.sources],
            "premises": list(self.premises),
            "rules": list(self.rules),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["KnowledgeFact"]:
        if not data:
            return None
        fact = cls(
            content=str(data.get("content", "")),
            kind=str(data.get("kind", KIND_FACT)),
            confidence=float(data.get("confidence", 0.5) or 0.5),
            premises=[str(p) for p in data.get("premises", [])],
            rules=[str(r) for r in data.get("rules", [])],
            id=str(data.get("id", "") or uuid.uuid4().hex[:12]),
            created_at=float(data.get("created_at", 0.0) or 0.0),
            updated_at=float(data.get("updated_at", 0.0) or 0.0),
        )
        for p in data.get("sources", []) or []:
            prov = Provenance.from_dict(p)
            if prov:
                fact.sources.append(prov)
        return fact

    def source_names(self) -> List[str]:
        return [p.short() for p in self.sources]


def make_provenance(
    source: str = "",
    url: str = "",
    author: str = "",
    date: float = 0.0,
    excerpt: str = "",
    document_version: str = "",
) -> Provenance:
    return Provenance(
        source=source,
        url=url,
        author=author,
        date=date,
        excerpt=excerpt,
        document_version=document_version,
    )
