"""Candidate Knowledge store (Architecture: separation of learning and response).

The Response Engine is strictly read-only. Anything the system may want to
learn from a conversation (including the assistant's own answers) never
enters the Knowledge Graph directly: it is first submitted as a
CandidateKnowledge and must be validated by the Knowledge Acquisition
Engine before consolidation.

Lifecycle: OBSERVED -> CANDIDATE -> VALIDATED -> ACQUIRED -> CONSOLIDATED,
with REJECTED / CONFLICTING / OBSOLETE as the non-progress exits. The full
transition table (R5) lives in core.knowledge_lifecycle; `pending` is kept
as a legacy alias of the formal CANDIDATE state for persisted candidates.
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
# R5 — formal lifecycle states surfaced on the candidate store. The store
# keeps operating with the legacy subset (pending/validated/rejected/
# conflicting/obsolete) but every transition is checked against the R5
# table via core.knowledge_lifecycle, and OBSERVED / ACQUIRED / CONSOLIDATED
# are valid persisted states.
STATE_OBSERVED = "observed"
STATE_ACQUIRED = "acquired"
STATE_CONSOLIDATED = "consolidated"

VALID_STATES = {
    STATE_PENDING, STATE_VALIDATED, STATE_REJECTED,
    STATE_CONFLICTING, STATE_OBSOLETE,
    STATE_OBSERVED, STATE_ACQUIRED, STATE_CONSOLIDATED,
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


def check_lifecycle_transition(from_state: str, to_state: str) -> bool:
    """R5 — validate a candidate state transition against the formal table.

    Legacy `pending` is normalized onto the formal CANDIDATE state inside
    core.knowledge_lifecycle; all other states map 1:1. Returns False (never
    raises) for an illegal move, so callers can log and refuse without
    breaking the validation pipeline.
    """
    from core.knowledge_lifecycle import can_transition
    try:
        return can_transition(from_state, to_state)
    except Exception:
        return False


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
    # F1 — contradiction records: classified conflicts between this candidate
    # and consolidated knowledge. Additive, persisted (to_dict/from_dict).
    # Never mutated by this module's classifiers: written only by the KAE when
    # a conflict is detected (validation path).
    contradictions: List[Dict[str, Any]] = field(default_factory=list)
    # R4 — multidimensional confidence, persisted per dimension. The scalar
    # `confidence` stays the composite decision value; each dimension tracks
    # a distinct evidence source so observability never collapses (R10: the
    # score is not the whole answer). Defaults to 0.0 so legacy persisted
    # candidates deserialize cleanly and report "unmeasured until validated".
    semantic_confidence: float = 0.0
    validation_confidence: float = 0.0
    evidence_confidence: float = 0.0
    acquisition_confidence: float = 0.0
    consolidation_confidence: float = 0.0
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
            "contradictions": [dict(c) for c in self.contradictions],
            "semantic_confidence": round(self.semantic_confidence, 3),
            "validation_confidence": round(self.validation_confidence, 3),
            "evidence_confidence": round(self.evidence_confidence, 3),
            "acquisition_confidence": round(self.acquisition_confidence, 3),
            "consolidation_confidence": round(self.consolidation_confidence, 3),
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
            contradictions=list(data.get("contradictions") or []),
            semantic_confidence=float(data.get("semantic_confidence", 0.0) or 0.0),
            validation_confidence=float(data.get("validation_confidence", 0.0) or 0.0),
            evidence_confidence=float(data.get("evidence_confidence", 0.0) or 0.0),
            acquisition_confidence=float(data.get("acquisition_confidence", 0.0) or 0.0),
            consolidation_confidence=float(data.get("consolidation_confidence", 0.0) or 0.0),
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
        dimensions: Optional[Dict[str, float]] = None,
    ) -> bool:
        candidate = self._candidates.get(candidate_id)
        if candidate is None or state not in VALID_STATES:
            return False
        # R5 — the formal lifecycle transition table is the contract. An
        # illegal move is logged (surface, never silent) but the pipeline is
        # not aborted: this store serves both the strict R5 path and legacy
        # flows that must keep working. `check_lifecycle_transition` maps the
        # legacy `pending` onto CANDIDATE before consulting the table.
        if not check_lifecycle_transition(candidate.state, state):
            log.warning(
                "R5 lifecycle: transizione %s -> %s non prevista dalla table "
                "(candidate %s); accettata per compatibilità, verificare il caller",
                candidate.state, state, candidate_id,
            )
        candidate.state = state
        candidate.state_reason = reason
        candidate.updated_at = time.time()
        if confidence is not None:
            candidate.confidence = max(0.0, min(1.0, confidence))
        # R4 — persist the five confidence dimensions alongside the scalar.
        # Each field is clamped and stored verbatim; callers (the KAE) decide
        # which dimension is measurable on which transition.
        if dimensions:
            candidate.semantic_confidence = max(0.0, min(1.0, float(
                dimensions.get("semantic_confidence", candidate.semantic_confidence))))
            candidate.validation_confidence = max(0.0, min(1.0, float(
                dimensions.get("validation_confidence", candidate.validation_confidence))))
            candidate.evidence_confidence = max(0.0, min(1.0, float(
                dimensions.get("evidence_confidence", candidate.evidence_confidence))))
            candidate.acquisition_confidence = max(0.0, min(1.0, float(
                dimensions.get("acquisition_confidence", candidate.acquisition_confidence))))
            candidate.consolidation_confidence = max(0.0, min(1.0, float(
                dimensions.get("consolidation_confidence", candidate.consolidation_confidence))))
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

    def record_contradiction(
        self,
        candidate_id: str,
        contradiction: Dict[str, Any],
        max_records: int = 20,
    ) -> bool:
        """F1 — append a classified contradiction record to a candidate.

        Read-only with respect to the KG: this only updates the candidate's
        in-memory/persisted contradiction list (additive, bounded). The KG is
        never touched here.
        """
        c = self._candidates.get(candidate_id)
        if c is None or not contradiction:
            return False
        c.contradictions = [dict(x) for x in c.contradictions]
        c.contradictions.append(dict(contradiction))
        if len(c.contradictions) > max_records:
            c.contradictions = c.contradictions[-max_records:]
        c.updated_at = time.time()
        return True

    def contradictions(self, limit: int = 100) -> List[Dict[str, Any]]:
        """F1 — all contradiction records across candidates (read-only)."""
        out: List[Dict[str, Any]] = []
        for c in self._candidates.values():
            for rec in (c.contradictions or []):
                out.append({**dict(rec), "candidate_id": c.id})
        out.sort(key=lambda r: r.get("created_at", 0), reverse=True)
        return out[:limit]

    def contradiction_count(self) -> int:
        return sum(len(c.contradictions or []) for c in self._candidates.values())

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

    # Eviction order when the store is over capacity: discarded first, open
    # work next, contradiction records last. Validated (and later lifecycle)
    # candidates are never evicted: their id is the ``validated:<id>`` rule of
    # a KG edge, so dropping them deletes the provenance of consolidated
    # knowledge. Over capacity with only those left, the store grows.
    _EVICTION_ORDER = (
        STATE_REJECTED,
        STATE_OBSOLETE,
        STATE_OBSERVED,
        STATE_PENDING,
        STATE_CONFLICTING,
    )

    def _trim(self) -> None:
        excess = len(self._candidates) - self.max_size
        if excess <= 0:
            return
        rank = {state: i for i, state in enumerate(self._EVICTION_ORDER)}
        evictable = sorted(
            (c for c in self._candidates.values() if c.state in rank),
            key=lambda c: (rank[c.state], c.updated_at),
        )
        for c in evictable[:excess]:
            self._candidates.pop(c.id, None)
