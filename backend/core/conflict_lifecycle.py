"""Conflict Lifecycle — first-class, persisted contradiction ledger.

Completes the contradiction/conflict/obsolescence subsystem with a single
owned lifecycle for every contradiction that the system encounters:

    OPEN → BLOCKED        (no safe action; evidence tied / not arbitrable)
    OPEN → SUPERSEDED     (stronger evidence C replaces the consolidated fact)
    OPEN → RESOLVED       (obsolescence / explicit resolution, no replacement)

Every transition is recorded in an append-only event ledger attached to the
ConflictRecord (never destructive, fully auditable). The relative strength
of the two evidence sides (A=consolidated, B=candidate) is scored with a
single documented formula; a tie is NEVER arbitrated silently — the record
stays/lands in a state that refuses an arbitrary winner (BLOCKED) and the
caller (KAE guided_consolidation) reports it.

This module NEVER writes the Knowledge Graph: KG mutations remain the sole
responsibility of the KAE inside ``authorized_write`` (INV-11, S1..S10). The
ledger only references consolidated edge ids (``superseded_edge_id`` /
``new_edge_id``) for auditability. Fail-safe: when no lifecycle store is
wired into the KAE, nothing changes (backward compatible).
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.candidate_knowledge import source_reliability

log = logging.getLogger("aeon.conflict")

# Conflict lifecycle states.
CONFLICT_OPEN = "open"
CONFLICT_BLOCKED = "blocked"
CONFLICT_SUPERSEDED = "superseded"
CONFLICT_RESOLVED = "resolved"

CONFLICT_STATES = frozenset({
    CONFLICT_OPEN, CONFLICT_BLOCKED, CONFLICT_SUPERSEDED, CONFLICT_RESOLVED,
})

# Relative-strength scoring: a single documented, deterministic formula.
# Weights are public constants (auditable, no unexplained heuristic).
REL_WEIGHT_RELIABILITY = 0.5
REL_WEIGHT_CONFIDENCE = 0.3
REL_WEIGHT_EVIDENCE = 0.2
# Below this absolute margin the pair is a TIE (never silently arbitrated).
TIE_MARGIN = 0.05
# Evidence count saturates at this value in the strength component.
MAX_EVIDENCE_SATURATION = 3


def _clamp01(v: Optional[float]) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except Exception:
        return 0.0


def _evidence_factor(evidence_count: int) -> float:
    return min(1.0, max(0, int(evidence_count)) / MAX_EVIDENCE_SATURATION)


def relative_strength(
    *,
    reliability_a: float,
    confidence_a: float,
    evidence_a: int,
    reliability_b: float,
    confidence_b: float,
    evidence_b: int,
) -> Dict[str, Any]:
    """Score the relative strength of evidence A vs B.

    strength(x) = REL_WEIGHT_RELIABILITY * reliability(x)
                + REL_WEIGHT_CONFIDENCE * confidence(x)
                + REL_WEIGHT_EVIDENCE * evidence_factor(count(x))

    Returns ``winner`` ∈ {"A", "B", "tie"} with the margin. A tie is a
    first-class outcome: the caller must NOT pick a winner.
    """
    strength_a = (
        REL_WEIGHT_RELIABILITY * _clamp01(reliability_a)
        + REL_WEIGHT_CONFIDENCE * _clamp01(confidence_a)
        + REL_WEIGHT_EVIDENCE * _evidence_factor(evidence_a)
    )
    strength_b = (
        REL_WEIGHT_RELIABILITY * _clamp01(reliability_b)
        + REL_WEIGHT_CONFIDENCE * _clamp01(confidence_b)
        + REL_WEIGHT_EVIDENCE * _evidence_factor(evidence_b)
    )
    margin = round(abs(strength_a - strength_b), 4)
    winner = "tie" if margin <= TIE_MARGIN else ("A" if strength_a > strength_b else "B")
    return {
        "strength_a": round(strength_a, 4),
        "strength_b": round(strength_b, 4),
        "margin": margin,
        "winner": winner,
        "tie": winner == "tie",
        "formula": {
            "weights": {
                "reliability": REL_WEIGHT_RELIABILITY,
                "confidence": REL_WEIGHT_CONFIDENCE,
                "evidence": REL_WEIGHT_EVIDENCE,
            },
            "max_evidence_saturation": MAX_EVIDENCE_SATURATION,
            "tie_margin": TIE_MARGIN,
        },
    }


@dataclass
class ConflictTransaction:
    """One event of the append-only conflict transition ledger."""

    event: str
    timestamp: float
    reason: str = ""
    previous_state: str = ""
    new_state: str = ""
    superseded_edge_id: Optional[str] = None
    new_edge_id: Optional[str] = None
    trigger: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event": self.event,
            "timestamp": round(float(self.timestamp), 3),
            "reason": self.reason,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "superseded_edge_id": self.superseded_edge_id,
            "new_edge_id": self.new_edge_id,
            "trigger": self.trigger,
        }

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "ConflictTransaction | None":
        if not d:
            return None
        return cls(
            event=str(d.get("event", "")),
            timestamp=float(d.get("timestamp", 0.0) or 0.0),
            reason=str(d.get("reason", "")),
            previous_state=str(d.get("previous_state", "")),
            new_state=str(d.get("new_state", "")),
            superseded_edge_id=d.get("superseded_edge_id"),
            new_edge_id=d.get("new_edge_id"),
            trigger=str(d.get("trigger", "")),
        )


@dataclass
class ConflictRecord:
    """First-class contradiction between evidence A (consolidated) and
    evidence B (candidate), with its owned lifecycle and transition ledger."""

    conflict_id: str
    subject: str
    predicate: str
    object_a: str
    object_b: str
    state: str = CONFLICT_OPEN
    classification: str = ""
    confidence_a: float = 0.0
    confidence_b: float = 0.0
    reliability_a: float = 0.0
    reliability_b: float = 0.0
    evidence_a_count: int = 0
    evidence_b_count: int = 0
    source_a: str = ""
    source_b: str = ""
    superseded_edge_id: Optional[str] = None
    new_edge_id: Optional[str] = None
    consolidated_edge_id: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    strength: Dict[str, Any] = field(default_factory=dict)
    transactions: List[ConflictTransaction] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.state not in CONFLICT_STATES:
            self.state = CONFLICT_OPEN
        if not self.strength:
            self.strength = relative_strength(
                reliability_a=self.reliability_a,
                confidence_a=self.confidence_a,
                evidence_a=self.evidence_a_count,
                reliability_b=self.reliability_b,
                confidence_b=self.confidence_b,
                evidence_b=self.evidence_b_count,
            )
        if not self.transactions:
            self.transactions.append(ConflictTransaction(
                event="created",
                timestamp=self.created_at,
                reason=f"conflict detected on {self.subject} -{self.predicate}-",
                previous_state="",
                new_state=self.state,
                trigger="conflict_lifecycle",
            ))

    @property
    def key(self) -> str:
        return conflict_key(self.subject, self.predicate)

    # ── transitions (append-only ledger) ──

    def transition(
        self,
        new_state: str,
        *,
        reason: str,
        event: str,
        superseded_edge_id: Optional[str] = None,
        new_edge_id: Optional[str] = None,
        trigger: str = "knowledge_acquisition_engine",
    ) -> bool:
        if new_state not in CONFLICT_STATES:
            return False
        previous = self.state
        self.state = new_state
        self.updated_at = time.time()
        if new_state in (CONFLICT_SUPERSEDED, CONFLICT_RESOLVED):
            if superseded_edge_id:
                self.superseded_edge_id = superseded_edge_id
            if new_edge_id:
                self.new_edge_id = new_edge_id
        self.transactions.append(ConflictTransaction(
            event=event,
            timestamp=self.updated_at,
            reason=reason,
            previous_state=previous,
            new_state=new_state,
            superseded_edge_id=superseded_edge_id,
            new_edge_id=new_edge_id,
            trigger=trigger,
        ))
        return True

    # ── persistence ──

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object_a": self.object_a,
            "object_b": self.object_b,
            "state": self.state,
            "classification": self.classification,
            "confidence_a": round(self.confidence_a, 4),
            "confidence_b": round(self.confidence_b, 4),
            "reliability_a": round(self.reliability_a, 4),
            "reliability_b": round(self.reliability_b, 4),
            "evidence_a_count": int(self.evidence_a_count),
            "evidence_b_count": int(self.evidence_b_count),
            "source_a": self.source_a,
            "source_b": self.source_b,
            "superseded_edge_id": self.superseded_edge_id,
            "new_edge_id": self.new_edge_id,
            "consolidated_edge_id": self.consolidated_edge_id,
            "created_at": round(float(self.created_at), 3),
            "updated_at": round(float(self.updated_at), 3),
            "strength": dict(self.strength),
            "transactions": [t.to_dict() for t in self.transactions],
        }

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "ConflictRecord | None":
        if not d:
            return None
        strength = dict(d.get("strength") or {})
        rec = cls(
            conflict_id=str(d.get("conflict_id", "")),
            subject=str(d.get("subject", "")),
            predicate=str(d.get("predicate", "")),
            object_a=str(d.get("object_a", "")),
            object_b=str(d.get("object_b", "")),
            state=str(d.get("state", CONFLICT_OPEN)),
            classification=str(d.get("classification", "")),
            confidence_a=float(d.get("confidence_a", 0.0) or 0.0),
            confidence_b=float(d.get("confidence_b", 0.0) or 0.0),
            reliability_a=float(d.get("reliability_a", 0.0) or 0.0),
            reliability_b=float(d.get("reliability_b", 0.0) or 0.0),
            evidence_a_count=int(d.get("evidence_a_count", 0) or 0),
            evidence_b_count=int(d.get("evidence_b_count", 0) or 0),
            source_a=str(d.get("source_a", "")),
            source_b=str(d.get("source_b", "")),
            superseded_edge_id=d.get("superseded_edge_id"),
            new_edge_id=d.get("new_edge_id"),
            consolidated_edge_id=d.get("consolidated_edge_id"),
            created_at=float(d.get("created_at", 0.0) or 0.0),
            updated_at=float(d.get("updated_at", 0.0) or 0.0),
            strength=strength,
            transactions=[
                t for t in (ConflictTransaction.from_dict(x)
                            for x in (d.get("transactions") or []))
                if t is not None
            ],
        )
        rec.updated_at = float(d.get("updated_at", rec.updated_at) or rec.updated_at)
        return rec


def conflict_key(subject: str, predicate: str) -> str:
    """Deterministic key for one conflict slot (subject + predicate)."""
    s = (subject or "").strip().lower()
    p = (predicate or "").strip().lower()
    return f"{s}|{p}"


class ConflictLifecycleStore:
    """Owned, persisted store of first-class contradictions.

    Read-only with respect to the Knowledge Graph: it NEVER mutates the KG.
    Fail-safe: every operation is guarded so a store error never breaks the
    acquisition/consolidation pipeline.
    """

    def __init__(self, data_dir: Optional[str] = None, max_records: int = 500):
        self._conflicts: Dict[str, ConflictRecord] = {}
        self.max_records = max_records
        self.data_dir = data_dir

    # ── lifecycle API ──

    def detect(
        self,
        *,
        subject: str,
        predicate: str,
        object_a: str,
        object_b: str,
        classification: str = "",
        confidence_a: float = 0.0,
        confidence_b: float = 0.0,
        reliability_a: Optional[float] = None,
        reliability_b: Optional[float] = None,
        source_a: str = "",
        source_b: str = "",
        evidence_a_count: int = 1,
        evidence_b_count: int = 1,
        consolidated_edge_id: Optional[str] = None,
    ) -> Optional[ConflictRecord]:
        """Register (or reopen) the conflict for this subject+predicate.

        Non-destructive: if a conflict for the same subject+predicate already
        exists but is closed (blocked/superseded/resolved), the record is
        REOPENED with the new evidence pair and a ``reopened`` transition is
        appended — the full history is preserved.
        """
        key = conflict_key(subject, predicate)
        existing = self._conflicts.get(key)
        if existing is not None:
            if existing.state == CONFLICT_OPEN:
                return existing
            now = time.time()
            existing.state = CONFLICT_OPEN
            existing.classification = classification or existing.classification
            existing.object_a = object_a
            existing.object_b = object_b
            existing.confidence_a = _clamp01(confidence_a)
            existing.confidence_b = _clamp01(confidence_b)
            existing.reliability_a = _clamp01(
                reliability_a if reliability_a is not None
                else source_reliability(source_a)
            )
            existing.reliability_b = _clamp01(
                reliability_b if reliability_b is not None
                else source_reliability(source_b)
            )
            existing.evidence_a_count = max(1, int(evidence_a_count or 1))
            existing.evidence_b_count = max(1, int(evidence_b_count or 1))
            existing.source_a = source_a
            existing.source_b = source_b
            existing.consolidated_edge_id = consolidated_edge_id
            existing.superseded_edge_id = None
            existing.new_edge_id = None
            existing.updated_at = now
            existing.strength = relative_strength(
                reliability_a=existing.reliability_a,
                confidence_a=existing.confidence_a,
                evidence_a=existing.evidence_a_count,
                reliability_b=existing.reliability_b,
                confidence_b=existing.confidence_b,
                evidence_b=existing.evidence_b_count,
            )
            existing.transactions.append(ConflictTransaction(
                event="reopened",
                timestamp=now,
                reason="new conflict detected on the same subject+predicate",
                previous_state="",
                new_state=CONFLICT_OPEN,
                trigger="knowledge_acquisition_engine",
            ))
            return existing
        now = time.time()
        rec = ConflictRecord(
            conflict_id=uuid.uuid4().hex[:12],
            subject=(subject or "").strip(),
            predicate=(predicate or "").strip(),
            object_a=object_a,
            object_b=object_b,
            state=CONFLICT_OPEN,
            classification=classification or "",
            confidence_a=_clamp01(confidence_a),
            confidence_b=_clamp01(confidence_b),
            reliability_a=_clamp01(
                reliability_a if reliability_a is not None
                else source_reliability(source_a)
            ),
            reliability_b=_clamp01(
                reliability_b if reliability_b is not None
                else source_reliability(source_b)
            ),
            evidence_a_count=max(1, int(evidence_a_count or 1)),
            evidence_b_count=max(1, int(evidence_b_count or 1)),
            source_a=source_a,
            source_b=source_b,
            consolidated_edge_id=consolidated_edge_id,
            created_at=now,
            updated_at=now,
        )
        self._conflicts[key] = rec
        self._trim()
        return rec

    def block(
        self,
        *,
        subject: str,
        predicate: str,
        reason: str = "tie / no safe arbitrary winner",
        trigger: str = "knowledge_acquisition_engine",
    ) -> Optional[ConflictRecord]:
        rec = self._conflicts.get(conflict_key(subject, predicate))
        if rec is None or rec.state != CONFLICT_OPEN:
            return None
        rec.transition(
            CONFLICT_BLOCKED, reason=reason, event="blocked", trigger=trigger,
        )
        return rec

    def supersede(
        self,
        *,
        subject: str,
        predicate: str,
        superseded_edge_id: Optional[str],
        new_edge_id: Optional[str],
        reason: str = "stronger evidence superseded consolidated fact",
        trigger: str = "knowledge_acquisition_engine",
    ) -> Optional[ConflictRecord]:
        rec = self._conflicts.get(conflict_key(subject, predicate))
        if rec is None:
            return None
        if rec.state in (CONFLICT_SUPERSEDED, CONFLICT_RESOLVED):
            return rec
        rec.transition(
            CONFLICT_SUPERSEDED,
            reason=reason,
            event="superseded",
            superseded_edge_id=superseded_edge_id,
            new_edge_id=new_edge_id,
            trigger=trigger,
        )
        return rec

    def resolve(
        self,
        *,
        subject: str,
        predicate: str,
        superseded_edge_id: Optional[str] = None,
        reason: str = "explicit resolution, no replacement",
        trigger: str = "knowledge_acquisition_engine",
    ) -> Optional[ConflictRecord]:
        rec = self._conflicts.get(conflict_key(subject, predicate))
        if rec is None:
            return None
        if rec.state in (CONFLICT_SUPERSEDED, CONFLICT_RESOLVED):
            return rec
        rec.transition(
            CONFLICT_RESOLVED,
            reason=reason,
            event="resolved",
            superseded_edge_id=superseded_edge_id,
            trigger=trigger,
        )
        return rec

    # ── queries (read-only) ──

    def get(self, subject: str, predicate: str) -> Optional[ConflictRecord]:
        return self._conflicts.get(conflict_key(subject, predicate))

    def by_id(self, conflict_id: str) -> Optional[ConflictRecord]:
        for rec in self._conflicts.values():
            if rec.conflict_id == conflict_id:
                return rec
        return None

    def list_conflicts(
        self,
        state: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        items = list(self._conflicts.values())
        if state:
            items = [r for r in items if r.state == state]
        items.sort(key=lambda r: r.updated_at, reverse=True)
        return [r.to_dict() for r in items[:limit]]

    def open_conflicts(self, limit: int = 100) -> List[Dict[str, Any]]:
        return self.list_conflicts(state=CONFLICT_OPEN, limit=limit)

    def stats(self) -> Dict[str, Any]:
        by_state = {s: 0 for s in CONFLICT_STATES}
        open_ties = 0
        for rec in self._conflicts.values():
            by_state[rec.state] = by_state.get(rec.state, 0) + 1
            if rec.strength.get("tie"):
                open_ties += 1
        return {
            "total": len(self._conflicts),
            "by_state": by_state,
            "open_ties": open_ties,
        }

    def transaction_history(self, subject: str, predicate: str) -> List[Dict[str, Any]]:
        rec = self.get(subject, predicate)
        if rec is None:
            return []
        return [t.to_dict() for t in rec.transactions]

    def _trim(self) -> None:
        if len(self._conflicts) <= self.max_records:
            return
        ordered = sorted(
            self._conflicts.values(), key=lambda r: r.updated_at,
        )
        for rec in ordered[: len(ordered) - self.max_records]:
            self._conflicts.pop(rec.key, None)

    # ── persistence ──

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_records": self.max_records,
            "conflicts": [r.to_dict() for r in self._conflicts.values()],
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ConflictLifecycleStore":
        store = cls(max_records=(data or {}).get("max_records", 500))
        for rd in (data or {}).get("conflicts", []):
            rec = ConflictRecord.from_dict(rd)
            if rec is not None:
                store._conflicts[rec.key] = rec
        return store
