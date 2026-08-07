from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional, Set

from models.epistemic_models import (
    BeliefRecord,
    BeliefRevision,
    EpistemicKind,
    ProvenanceSource,
)

# Internal provenance can never count as independent evidence for a FACT:
# the system cannot certify its own claims. This is the anti-self-confirmation
# guard: FACT requires >= 2 DISTINCT external sources and no open conflict.
SOURCE_TO_KIND = {
    ProvenanceSource.USER: EpistemicKind.OBSERVATION,
    ProvenanceSource.WEB: EpistemicKind.CLAIM,
    ProvenanceSource.FILE: EpistemicKind.CLAIM,
    ProvenanceSource.SENSOR: EpistemicKind.OBSERVATION,
    ProvenanceSource.INTERNAL_INFERENCE: EpistemicKind.INFERENCE,
    ProvenanceSource.INTERNAL_HYPOTHESIS: EpistemicKind.HYPOTHESIS,
}

FACT_MIN_INDEPENDENT_SOURCES = 2
MAX_BELIEFS = 2000


def _norm(content: str) -> str:
    return " ".join(str(content).lower().split())


class MemoryOfChange:
    """Explicit, traceable belief store: every belief carries an epistemic
    kind, provenance and confidence, and every change is recorded as a
    revision (v1 -> evidence -> v2).

    Deliberately separate from the evolutionary memory: it is NOT subject to
    decay/forgetting so belief revisions remain auditable. The in-memory cap
    (MAX_BELIEFS) only bounds memory growth, it never weakens a belief."""
    __slots__ = ("_beliefs", "_by_content", "_revisions", "_max_beliefs",
                 "_correct", "_total")

    def __init__(self, max_beliefs: int = MAX_BELIEFS):
        self._beliefs: Dict[str, BeliefRecord] = {}
        self._by_content: Dict[str, str] = {}
        self._revisions: Dict[str, List[BeliefRevision]] = {}
        self._max_beliefs = max_beliefs
        self._correct = 0
        self._total = 0

    # ── belief lifecycle ───────────────────────────────────────

    def resolve_kind(self, source: str) -> EpistemicKind:
        return SOURCE_TO_KIND.get(ProvenanceSource(source), EpistemicKind.CLAIM)

    def get_or_create_belief(
        self, content: str, source: str, confidence: float,
        context: str = "", rationale: str = "", conflict_id: Optional[str] = None,
    ) -> BeliefRecord:
        source_enum = ProvenanceSource(source)
        kind = self.resolve_kind(source)
        key = _norm(content)
        belief_id = self._by_content.get(key)
        if belief_id is not None:
            b = self._beliefs[belief_id]
            self._merge_evidence(b, source_enum)
            if conflict_id and conflict_id not in b.conflict_ids:
                b.conflict_ids.append(conflict_id)
                b.status = EpistemicKind.CONFLICT.value
                b.confidence = round(min(b.confidence, confidence * 0.6), 4)
                b.rationale = (b.rationale + f"; contradicted by {conflict_id}"
                               ).strip("; ")
            elif not conflict_id and not b.conflict_ids:
                b.confidence = round(max(b.confidence, confidence), 4)
            self._maybe_escalate(b)
            b.updated_at = time.time()
            return b

        if len(self._beliefs) >= self._max_beliefs:
            oldest = min(self._beliefs, key=lambda k: self._beliefs[k].updated_at)
            old = self._beliefs.pop(oldest)
            if _norm(old.content) in self._by_content:
                del self._by_content[_norm(old.content)]

        b = BeliefRecord(
            belief_id=uuid.uuid4().hex[:12],
            content=content,
            kind=kind,
            status="conflict" if conflict_id else self._status_for(kind),
            confidence=round(confidence, 4),
            provenance=source_enum.value,
            source=source_enum.value,
            context=context,
            rationale=rationale,
            evidence_sources=[source_enum.value],
            independent_sources=[source_enum.value] if source_enum.is_external else [],
            conflict_ids=[conflict_id] if conflict_id else [],
            version=1,
        )
        self._beliefs[b.belief_id] = b
        self._by_content[key] = b.belief_id
        self._maybe_escalate(b)
        return b

    def _merge_evidence(self, b: BeliefRecord, src: ProvenanceSource) -> None:
        if src.value not in b.evidence_sources:
            b.evidence_sources.append(src.value)
        if src.is_external and src.value not in b.independent_sources:
            b.independent_sources.append(src.value)

    @staticmethod
    def _status_for(kind: EpistemicKind) -> str:
        if kind == EpistemicKind.FACT:
            return "validated"
        if kind == EpistemicKind.HYPOTHESIS:
            return "hypothesis"
        return "uncertain"

    def _maybe_escalate(self, b: BeliefRecord) -> None:
        if (b.conflict_ids):
            return
        if (len(b.independent_sources) >= FACT_MIN_INDEPENDENT_SOURCES
                and b.kind != EpistemicKind.FACT):
            b.kind = EpistemicKind.FACT
            b.status = "validated"
            b.rationale = (b.rationale + "; escalated to fact: "
                           + " ".join(sorted(b.independent_sources))).strip("; ")

    def get_beliefs(self, status: Optional[str] = None,
                    kind: Optional[str] = None) -> List[BeliefRecord]:
        out = []
        for b in self._beliefs.values():
            if status and b.status != status:
                continue
            if kind and b.kind.value != kind:
                continue
            out.append(b)
        return out

    def get_belief(self, belief_id: str) -> Optional[BeliefRecord]:
        return self._beliefs.get(belief_id)

    def find_belief(self, content: str) -> Optional[BeliefRecord]:
        belief_id = self._by_content.get(_norm(content))
        return self._beliefs.get(belief_id) if belief_id else None

    # ── evidence evaluation / revision ─────────────────────────

    def evaluate_evidence(self, old_confidence: float, new_confidence: float,
                          source_quality: float = 0.5, independent: int = 1,
                          temporal_valid: int = 1, direct: int = 1) -> tuple:
        """Deterministic score in [0,1] of whether the new evidence should
        flip the existing belief. Revision happens when score >= 0.5."""
        score = (0.25 * new_confidence + 0.25 * source_quality
                 + 0.15 * independent + 0.15 * temporal_valid
                 + 0.10 * direct - 0.10 * old_confidence)
        return score >= 0.5, round(float(score), 3)

    def maybe_revise(self, belief: BeliefRecord, conflict_id: str,
                     evidence: str = "", rationale: str = "",
                     source_quality: float = 0.5, independent: int = 1,
                     temporal_valid: int = 1, direct: int = 1,
                     new_confidence: Optional[float] = None) -> Optional[BeliefRevision]:
        """If the new evidence is strong enough, record the v1 -> v2 revision
        and downgrade the belief. Returns the revision (or None if kept)."""
        new_conf = new_confidence if new_confidence is not None else belief.confidence
        revise, score = self.evaluate_evidence(
            belief.confidence, new_conf, source_quality, independent,
            temporal_valid, direct)
        if not revise:
            return None
        old_conf, old_status = belief.confidence, belief.status
        belief.confidence = round(min(belief.confidence, 0.4), 4)
        belief.status = EpistemicKind.CONFLICT.value
        belief.conflict_ids.append(conflict_id)
        belief.version += 1
        belief.updated_at = time.time()
        if rationale:
            belief.rationale = (belief.rationale + "; " + rationale).strip("; ")
        revision = BeliefRevision(
            revision_id=uuid.uuid4().hex[:12],
            belief_id=belief.belief_id,
            content=belief.content,
            previous_belief=belief.content,
            new_belief=belief.content,
            conflict_id=conflict_id,
            evidence=evidence,
            rationale=f"evidence_score={score}; {rationale}".strip("; "),
            provenance=belief.provenance,
            confidence_old=old_conf,
            confidence_new=belief.confidence,
            status_old=old_status,
            status_new=belief.status,
        )
        self._revisions.setdefault(belief.belief_id, []).append(revision)
        self._total += 1
        return revision

    def mark_revision_correct(self, revision_id: str, correct: bool) -> bool:
        for revs in self._revisions.values():
            for r in revs:
                if r.revision_id == revision_id:
                    r.correct = bool(correct)
                    if bool(correct):
                        self._correct += 1
                    return True
        return False

    def get_revisions(self, belief_id: Optional[str] = None,
                      limit: int = 100) -> List[BeliefRevision]:
        if belief_id:
            revs = self._revisions.get(belief_id, [])
        else:
            revs = [r for rs in self._revisions.values() for r in rs]
        return revs[-limit:]

    # ── metrics ────────────────────────────────────────────────

    def get_metrics(self) -> Dict[str, Any]:
        beliefs = list(self._beliefs.values())
        external_count = sum(1 for b in beliefs if b.independent_sources)
        multi_source = sum(1 for b in beliefs
                           if len(b.independent_sources) >= FACT_MIN_INDEPENDENT_SOURCES)
        valid_prov = sum(1 for b in beliefs
                         if ProvenanceSource(b.provenance) in ProvenanceSource)
        return {
            "total_beliefs": len(beliefs),
            "total_revisions": self._total,
            "revision_accuracy": round(self._correct / (self._total or 1), 6),
            "external_evidence_beliefs": external_count,
            "multi_source_beliefs": multi_source,
            "fact_beliefs": sum(1 for b in beliefs
                                if b.kind == EpistemicKind.FACT),
            "conflict_beliefs": sum(1 for b in beliefs
                                    if b.status == EpistemicKind.CONFLICT.value),
            "provenance_completeness": round(valid_prov / (len(beliefs) or 1), 6),
            "decay_applied": False,
        }

    # ── persistence ────────────────────────────────────────────

    def persist(self) -> Dict[str, Any]:
        return {
            "beliefs": [b.to_dict() for b in self._beliefs.values()],
            "revisions": [r.to_dict() for rs in self._revisions.values() for r in rs],
            "correct": self._correct,
            "total": self._total,
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self._beliefs = {}
        self._by_content = {}
        for b in data.get("beliefs", []):
            rec = BeliefRecord.from_dict(b)
            self._beliefs[rec.belief_id] = rec
            self._by_content[_norm(rec.content)] = rec.belief_id
        self._revisions = {}
        for r in data.get("revisions", []):
            rev = BeliefRevision.from_dict(r)
            self._revisions.setdefault(rev.belief_id, []).append(rev)
        self._correct = int(data.get("correct", 0))
        self._total = int(data.get("total", 0))

    def get_state(self) -> Dict[str, Any]:
        return {
            "beliefs": len(self._beliefs),
            "revisions": self._total,
            "facts": sum(1 for b in self._beliefs.values()
                         if b.kind == EpistemicKind.FACT),
            "conflicts": sum(1 for b in self._beliefs.values()
                             if b.status == EpistemicKind.CONFLICT.value),
        }
