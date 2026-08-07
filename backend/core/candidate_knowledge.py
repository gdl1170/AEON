"""Candidate Knowledge store (Architecture: separation of learning and response).

The Response Engine is strictly read-only. Anything the system may want to
learn from a conversation (including the assistant's own answers) never
enters the Knowledge Graph directly: it is first submitted as a
CandidateKnowledge and must be validated by the Knowledge Acquisition
Engine before consolidation.

Lifecycle: pending -> validated | rejected | conflicting -> obsolete
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.knowledge_facts import Provenance

log = logging.getLogger("aeon")

STATE_PENDING = "pending"
STATE_VALIDATED = "validated"
STATE_REJECTED = "rejected"
STATE_CONFLICTING = "conflicting"
STATE_OBSOLETE = "obsolete"

VALID_STATES = {
    STATE_PENDING, STATE_VALIDATED, STATE_REJECTED,
    STATE_CONFLICTING, STATE_OBSOLETE,
}

# Source reliability classes (input to the dynamic confidence model).
SOURCE_RELIABILITY = {
    "document": 0.9,        # analyzed file/document
    "knowledge_graph": 0.9,  # consolidated knowledge
    "user_statement": 0.7,  # direct user assertion
    "reasoning": 0.6,       # internally derived inference
    "llm_answer": 0.5,      # assistant generated answer (self-reinforcement guard)
    "feedback": 0.6,        # user feedback/correction
    "default": 0.5,
}


def source_reliability(source: str) -> float:
    """Reliability class for a source.

    Uploaded files and scanned web content are analysed documents: they map
    to the ``document`` reliability class (0.9) so genuinely valid extractions
    can pass the validation gate. The raw label (``file:...``/``web:...``) is
    still preserved for provenance and fingerprinting.
    """
    s = (source or "default").lower()
    if s.startswith(("file:", "web:")) or s in SOURCE_RELIABILITY:
        return SOURCE_RELIABILITY.get(s, SOURCE_RELIABILITY["document"])
    return SOURCE_RELIABILITY["default"]


def fingerprint_of(subject: str, predicate: str, object: str, source: str = "") -> str:
    """Deterministic document/fact fingerprint used for preventive deduplication.

    hash(normalised_text + source + domain): re-uploading the same document
    (or re-extracting the same fact) yields the same fingerprint, so the caller
    can touch the existing candidate instead of creating a duplicate.
    """
    import hashlib
    import re

    def _n(t: str) -> str:
        return re.sub(r"[^a-z0-9à-ü]+", "", (t or "").lower())

    raw = "{}|{}|{}|{}".format(
        _n(subject), _n(predicate), _n(object), _n(source),
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


@dataclass
class CandidateKnowledge:
    """A candidate fact awaiting validation before entering the KG."""

    subject: str
    predicate: str
    object: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    source: str = "default"
    extraction_confidence: float = 0.5
    evidence: List[str] = field(default_factory=list)
    context: str = ""
    state: str = STATE_PENDING
    state_reason: str = ""
    confidence: float = 0.0
    source_reliability: float = 0.0
    independent_sources: int = 1
    created_at: float = 0.0
    updated_at: float = 0.0
    provenance: List[Provenance] = field(default_factory=list)
    validated_at: Optional[float] = None
    # Preventive-dedup counters (objective 6): re-encountering the same
    # document/fact touches these instead of inserting a new candidate.
    fingerprint: str = ""
    access_count: int = 1
    last_seen: float = 0.0
    source_hits: int = 1
    # FASE 5.2.E — ordered re-validation runs. Kept in-memory only on purpose:
    # it is NOT part of to_dict/from_dict so the persisted format stays stable.
    validation_history: List[Dict[str, Any]] = field(
        default_factory=list, init=False, repr=False, compare=False,
    )

    def __post_init__(self) -> None:
        now = time.time()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now
        if not self.id:
            self.id = uuid.uuid4().hex[:12]
        if self.state not in VALID_STATES:
            self.state = STATE_PENDING
        if self.source_reliability <= 0.0:
            self.source_reliability = source_reliability(self.source)
        if not self.fingerprint:
            self.fingerprint = fingerprint_of(
                self.subject, self.predicate, self.object, self.source,
            )
        if self.last_seen <= 0.0:
            self.last_seen = now

    def touch(self, source_hit: bool = True) -> None:
        """Document/fact re-encountered: bump dedup counters, never duplicate."""
        self.access_count += 1
        self.last_seen = time.time()
        if source_hit:
            self.source_hits += 1
        self.updated_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "source": self.source,
            "extraction_confidence": round(self.extraction_confidence, 3),
            "evidence": self.evidence,
            "context": self.context,
            "state": self.state,
            "state_reason": self.state_reason,
            "confidence": round(self.confidence, 3),
            "source_reliability": round(self.source_reliability, 3),
            "independent_sources": self.independent_sources,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": [p.to_dict() for p in self.provenance],
            "validated_at": self.validated_at,
            "fingerprint": self.fingerprint,
            "access_count": self.access_count,
            "last_seen": self.last_seen,
            "source_hits": self.source_hits,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "CandidateKnowledge | None":
        if not data:
            return None
        try:
            from core.knowledge_facts import Provenance as P
            prov = [P.from_dict(p) for p in (data.get("provenance") or [])]
        except Exception:
            prov = []
        return cls(
            id=data.get("id", ""),
            subject=data.get("subject", ""),
            predicate=data.get("predicate", ""),
            object=data.get("object", ""),
            source=data.get("source", "default"),
            extraction_confidence=data.get("extraction_confidence", 0.5),
            evidence=data.get("evidence", []),
            context=data.get("context", ""),
            state=data.get("state", STATE_PENDING),
            state_reason=data.get("state_reason", ""),
            confidence=data.get("confidence", 0.0),
            source_reliability=data.get("source_reliability", 0.5),
            independent_sources=data.get("independent_sources", 1),
            created_at=data.get("created_at", 0.0),
            updated_at=data.get("updated_at", 0.0),
            provenance=prov,
            validated_at=data.get("validated_at"),
            fingerprint=data.get("fingerprint", ""),
            access_count=int(data.get("access_count", 1) or 1),
            last_seen=float(data.get("last_seen", 0.0) or 0.0),
            source_hits=int(data.get("source_hits", 1) or 1),
        )


class CandidateKnowledgeStore:
    """Holds every candidate submitted by the response path.

    Candidates never mutate the Knowledge Graph: consolidation happens only
    when the Knowledge Acquisition Engine validates them.
    """

    def __init__(self, max_size: int = 2000):
        self._candidates: Dict[str, CandidateKnowledge] = {}
        self.max_size = max_size

    # ── Public API ──

    def add(self, candidate: CandidateKnowledge) -> CandidateKnowledge:
        self._candidates[candidate.id] = candidate
        self._trim()
        return candidate

    @staticmethod
    def _norm_key(text: str) -> str:
        """Aggressive normalization for duplicate detection."""
        import re
        return re.sub(r"[^a-z0-9]+", "", (text or "").lower())

    @staticmethod
    def _canonical_url(url: str) -> str:
        """Canonical URL: scheme+host+path (ignoring scheme/host case and
        trailing slash); params/query stripped unless meaningful."""
        from urllib.parse import urlparse, urlunparse
        try:
            u = urlparse((url or "").strip())
            if u.scheme not in ("http", "https") or not u.netloc:
                return ""
            host = u.netloc.lower()
            path = u.path.rstrip("/") or "/"
            return urlunparse((u.scheme, host, path, "", "", ""))
        except Exception:
            return ""

    def find_equivalent(
        self,
        subject: str,
        predicate: str,
        object: str,
        url: str = "",
    ) -> Optional[CandidateKnowledge]:
        """Return an existing active candidate that represents the same fact
        (same normalized SPO, or same subject/object from the same canonical
        URL) so callers can merge evidence instead of inserting a duplicate."""
        sk = self._norm_key(subject)
        pk = self._norm_key(predicate)
        ok = self._norm_key(object)
        if not sk or not ok:
            return None
        for c in self._candidates.values():
            if c.state not in (STATE_PENDING, STATE_CONFLICTING, STATE_VALIDATED):
                continue
            if (self._norm_key(c.subject) == sk and
                    self._norm_key(c.predicate) == pk and
                    self._norm_key(c.object) == ok):
                return c
        c_url = self._canonical_url(url)
        if c_url:
            for c in self._candidates.values():
                if c.state not in (STATE_PENDING, STATE_CONFLICTING, STATE_VALIDATED):
                    continue
                if self._norm_key(c.object) != ok:
                    continue
                for p in (c.provenance or []):
                    if self._canonical_url(getattr(p, "url", "") or "") == c_url:
                        return c
        return None

    def find_by_fingerprint(self, fingerprint: str) -> Optional[CandidateKnowledge]:
        """Return any existing candidate with the same document/fact
        fingerprint (preventive deduplication, objective 6)."""
        if not fingerprint:
            return None
        for c in self._candidates.values():
            if c.fingerprint == fingerprint:
                return c
        return None

    def touch(self, candidate_id: str, source_hit: bool = True) -> bool:
        """Re-encountered document/fact: bump access counters instead of
        inserting a duplicate. Returns True if the candidate was found."""
        c = self._candidates.get(candidate_id)
        if c is None:
            return False
        c.touch(source_hit=source_hit)
        return True

    def total(self) -> int:
        return len(self._candidates)

    def validated(self) -> int:
        return self.count(STATE_VALIDATED)

    def rejected(self) -> int:
        return self.count(STATE_REJECTED)

    def merge(
        self,
        candidate: CandidateKnowledge,
        evidence: Optional[List[str]] = None,
        context: str = "",
        independent: bool = True,
    ) -> bool:
        """Merge new evidence/context/source into an existing candidate
        (duplicate resolution): evidence is appended, context extended and the
        independent-source count incremented."""
        for e in (evidence or []):
            if e and e not in candidate.evidence:
                candidate.evidence.append(e)
        if context and context not in (candidate.context or ""):
            candidate.context = ("%s %s" % (candidate.context, context)).strip()
        if independent:
            candidate.independent_sources += 1
        candidate.updated_at = time.time()
        return True

    def get(self, candidate_id: str) -> Optional[CandidateKnowledge]:
        return self._candidates.get(candidate_id)

    def update_state(
        self,
        candidate_id: str,
        state: str,
        reason: str = "",
        confidence: Optional[float] = None,
    ) -> bool:
        candidate = self._candidates.get(candidate_id)
        if candidate is None or state not in VALID_STATES:
            return False
        candidate.state = state
        candidate.state_reason = reason
        candidate.updated_at = time.time()
        if confidence is not None:
            candidate.confidence = max(0.0, min(1.0, confidence))
        if state in (STATE_VALIDATED, STATE_REJECTED, STATE_CONFLICTING):
            candidate.validated_at = time.time()
        return True

    def confirm_source(self, candidate_id: str) -> bool:
        """Register an independent confirmation of a pending candidate."""
        candidate = self._candidates.get(candidate_id)
        if candidate is None or candidate.state != STATE_PENDING:
            return False
        candidate.independent_sources += 1
        candidate.updated_at = time.time()
        return True

    def list_by_state(self, state: Optional[str] = None, limit: int = 100) -> List[CandidateKnowledge]:
        items = list(self._candidates.values())
        if state:
            items = [c for c in items if c.state == state]
        items.sort(key=lambda c: c.updated_at, reverse=True)
        return items[:limit]

    def pending(self, limit: int = 100) -> List[CandidateKnowledge]:
        return self.list_by_state(STATE_PENDING, limit)

    def count(self, state: Optional[str] = None) -> int:
        if state is None:
            return len(self._candidates)
        return sum(1 for c in self._candidates.values() if c.state == state)

    def all(self) -> List[CandidateKnowledge]:
        return list(self._candidates.values())

    def mark_obsolete(self, predicate: str, subject: Optional[str] = None) -> int:
        """Mark candidates matching a predicate as obsolete (e.g. after a
        correction supersedes them). Returns the number of candidates marked."""
        marked = 0
        now = time.time()
        for c in self._candidates.values():
            if c.predicate != predicate:
                continue
            if subject is not None and c.subject != subject:
                continue
            if c.state in (STATE_PENDING, STATE_VALIDATED):
                c.state = STATE_OBSOLETE
                c.state_reason = "superseded by correction"
                c.updated_at = now
                marked += 1
        return marked

    def stats(self) -> Dict[str, Any]:
        states = {s: self.count(s) for s in VALID_STATES}
        return {
            "total": len(self._candidates),
            "by_state": states,
        }

    # ── Persistence ──

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_size": self.max_size,
            "candidates": [c.to_dict() for c in self._candidates.values()],
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "CandidateKnowledgeStore":
        store = cls(max_size=(data or {}).get("max_size", 2000))
        for cd in (data or {}).get("candidates", []):
            candidate = CandidateKnowledge.from_dict(cd)
            if candidate is not None:
                store._candidates[candidate.id] = candidate
        return store

    def _trim(self) -> None:
        if len(self._candidates) <= self.max_size:
            return
        ordered = sorted(
            self._candidates.values(),
            key=lambda c: c.updated_at,
        )
        for c in ordered[: len(ordered) - self.max_size]:
            self._candidates.pop(c.id, None)
