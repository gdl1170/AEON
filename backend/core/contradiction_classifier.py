"""F1 — Contradiction classification as a cognitive capability.

When a candidate conflicts with consolidated knowledge, AEON does not
automatically overwrite anything. This module classifies the conflict using
the taxonomy from the operational prompt (§16):

    CONFIRM    — a new independent source corroborates an existing consolidated
                 fact (same SPO).
    CONTRADICT — same SPO with a different object and comparable sources.
    EXTEND     — same subject, more specific / additional predicate-object.
    CORRECT    — a more reliable source provides a different object for the
                 same SPO (candidate is candidate for correction; the KG is
                 NOT touched by F1).
    OBSOLETE   — temporal evidence (recency / temporal markers) suggests the
                 consolidated fact is superseded.
    UPDATE     — a variant of the same fact with new information.
    IRRELEVANT — no real semantic relation to the consolidated knowledge.

The classifier is READ-ONLY with respect to the Knowledge Graph and Memory:
it never writes the KG, never promotes memory to knowledge, and never mutates
any candidate. It only produces a decision record. All KG writes remain
exclusively in ``authorized_write()`` (INV-01..18).
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List

log = logging.getLogger("aeon.contradiction")

# Classification labels (§16).
CLASS_CONFIRM = "confirm"
CLASS_CONTRADICT = "contradict"
CLASS_EXTEND = "extend"
CLASS_CORRECT = "correct"
CLASS_OBSOLETE = "obsolete"
CLASS_UPDATE = "update"
CLASS_IRRELEVANT = "irrelevant"

CLASS_LABELS = {
    CLASS_CONFIRM: "CONFIRM",
    CLASS_CONTRADICT: "CONTRADICT",
    CLASS_EXTEND: "EXTEND",
    CLASS_CORRECT: "CORRECT",
    CLASS_OBSOLETE: "OBSOLETE",
    CLASS_UPDATE: "UPDATE",
    CLASS_IRRELEVANT: "IRRELEVANT",
}

_TEMPORAL_MARKERS = [
    "durante", "prima", "dopo", "oggi", "ieri", "recentemente",
    "nel 20", "nel 19", "anni fa", "attualmente", "fino al",
    "during", "before", "after", "today", "recently", "until", "now",
]

_UNCERTAIN_MARKERS = [
    "forse", "probabilmente", "potrebbe", "dicono che", "secondo alcuni",
    "maybe", "perhaps", "probably", "might", "some say",
]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9à-ü]+", "", (text or "").lower())


def _has_marker(text: str, markers: List[str]) -> bool:
    t = (text or "").lower()
    return any(m in t for m in markers)


class ContradictionDecision:
    """A classified conflict between a candidate and consolidated knowledge.

    Carries provenance: the candidate, the conflicting consolidated edge
    (label/relation/confidence), the classification and a short rationale.
    """

    __slots__ = (
        "classification", "candidate_id", "subject", "predicate", "object",
        "consolidated_label", "consolidated_confidence",
        "candidate_source_reliability", "consolidated_source_reliability",
        "reason", "created_at", "auto",
    )

    def __init__(
        self,
        classification: str,
        candidate_id: str,
        subject: str,
        predicate: str,
        object: str,
        consolidated_label: str = "",
        consolidated_confidence: float = 0.0,
        candidate_source_reliability: float = 0.0,
        consolidated_source_reliability: float = 0.0,
        reason: str = "",
        auto: bool = True,
    ) -> None:
        self.classification = classification
        self.candidate_id = candidate_id
        self.subject = subject
        self.predicate = predicate
        self.object = object
        self.consolidated_label = consolidated_label
        self.consolidated_confidence = consolidated_confidence
        self.candidate_source_reliability = candidate_source_reliability
        self.consolidated_source_reliability = consolidated_source_reliability
        self.reason = reason
        self.created_at = time.time()
        self.auto = auto

    def to_dict(self) -> Dict[str, Any]:
        return {
            "classification": self.classification,
            "label": CLASS_LABELS.get(self.classification, self.classification),
            "candidate_id": self.candidate_id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "consolidated_label": self.consolidated_label,
            "consolidated_confidence": round(self.consolidated_confidence, 3),
            "candidate_source_reliability": round(self.candidate_source_reliability, 3),
            "consolidated_source_reliability": round(self.consolidated_source_reliability, 3),
            "reason": self.reason,
            "created_at": self.created_at,
            "auto": self.auto,
        }


class ContradictionClassifier:
    """Classifies a candidate-vs-consolidated conflict (§16 taxonomy).

    Read-only: never mutates the KG, memory or candidates. The KAE decides
    what to do with the classification (currently: record on the candidate).
    """

    def __init__(
        self,
        source_reliability_fn: Any = None,
    ) -> None:
        from core.candidate_knowledge import source_reliability as _default_rel

        self._source_reliability = source_reliability_fn or _default_rel
        # Margin below which a source is considered more reliable than the
        # consolidated evidence (heuristic, documented).
        self.reliability_gap = 0.15
        self.semantic_overlap_threshold = 0.6

    # ── helpers ──

    def _reliability(self, source: str) -> float:
        try:
            return float(self._source_reliability(source))
        except Exception:
            return 0.5

    @staticmethod
    def _same_spo(
        subject: str, predicate: str, object: str,
        cons_label: str,
    ) -> bool:
        return _norm(cons_label) == _norm(object)

    @staticmethod
    def _same_subject_predicate(
        subject: str, predicate: str, cons_label: str, cons_relation: str,
    ) -> bool:
        return _norm(cons_label) != "" and _norm(cons_relation) == _norm(predicate)

    @staticmethod
    def _is_more_specific(object: str, cons_label: str) -> bool:
        o, c = _norm(object), _norm(cons_label)
        if not o or not c:
            return False
        if o == c:
            return False
        # candidate object contains the consolidated object -> more specific.
        return c in o

    # ── main API ──

    def classify(
        self,
        *,
        candidate_id: str,
        subject: str,
        predicate: str,
        object: str,
        source: str = "default",
        candidate_confidence: float = 0.0,
        consolidated_label: str = "",
        consolidated_relation: str = "",
        consolidated_confidence: float = 0.0,
        consolidated_source: str = "default",
        context: str = "",
    ) -> ContradictionDecision:
        """Classify the conflict between a candidate and one consolidated edge.

        Returns a ContradictionDecision (read-only; no mutation anywhere).
        """
        cand_rel = self._reliability(source)
        cons_rel = self._reliability(consolidated_source)
        more_reliable = cand_rel >= cons_rel + self.reliability_gap
        temporal = _has_marker(f"{object} {context}", _TEMPORAL_MARKERS)
        uncertain = _has_marker(object, _UNCERTAIN_MARKERS)

        same_spo = self._same_spo(subject, predicate, object, consolidated_label)
        same_sp = self._same_subject_predicate(
            subject, predicate, consolidated_label, consolidated_relation,
        )

        # CONFIRM — same fact, corroboration.
        if same_spo:
            return ContradictionDecision(
                CLASS_CONFIRM, candidate_id, subject, predicate, object,
                consolidated_label=consolidated_label,
                consolidated_confidence=consolidated_confidence,
                candidate_source_reliability=cand_rel,
                consolidated_source_reliability=cons_rel,
                reason="same SPO as consolidated knowledge: corroboration",
            )

        # EXTEND — same subject, more specific object.
        if _norm(subject) and self._is_more_specific(object, consolidated_label) and same_sp:
            return ContradictionDecision(
                CLASS_EXTEND, candidate_id, subject, predicate, object,
                consolidated_label=consolidated_label,
                consolidated_confidence=consolidated_confidence,
                candidate_source_reliability=cand_rel,
                consolidated_source_reliability=cons_rel,
                reason="more specific object for the same subject",
            )

        # OBSOLETE — temporal evidence.
        if temporal and (more_reliable or candidate_confidence >= 0.6):
            return ContradictionDecision(
                CLASS_OBSOLETE, candidate_id, subject, predicate, object,
                consolidated_label=consolidated_label,
                consolidated_confidence=consolidated_confidence,
                candidate_source_reliability=cand_rel,
                consolidated_source_reliability=cons_rel,
                reason="temporal marker + reliable source: candidate supersedes",
            )

        # CORRECT — same SP relation, different object, better source.
        if same_sp and not uncertain and more_reliable:
            return ContradictionDecision(
                CLASS_CORRECT, candidate_id, subject, predicate, object,
                consolidated_label=consolidated_label,
                consolidated_confidence=consolidated_confidence,
                candidate_source_reliability=cand_rel,
                consolidated_source_reliability=cons_rel,
                reason="same relation, different object, more reliable source",
            )

        # CONTRADICT / UPDATE — same SP, different object, comparable sources.
        # UPDATE is a variant expressed with uncertainty (apparent); a plain
        # direct conflict on the same subject+relation is CONTRADICT.
        if same_sp:
            cls = CLASS_UPDATE if uncertain else CLASS_CONTRADICT
            reason = (
                "same relation, different object, uncertain variant"
                if uncertain
                else "conflicting claim on the same relation"
            )
            return ContradictionDecision(
                cls, candidate_id, subject, predicate, object,
                consolidated_label=consolidated_label,
                consolidated_confidence=consolidated_confidence,
                candidate_source_reliability=cand_rel,
                consolidated_source_reliability=cons_rel,
                reason=reason,
            )

        # CONTRADICT — same subject or same relation, different target.
        if _norm(subject) == _norm(consolidated_label) or _norm(predicate) == _norm(consolidated_relation):
            return ContradictionDecision(
                CLASS_CONTRADICT, candidate_id, subject, predicate, object,
                consolidated_label=consolidated_label,
                consolidated_confidence=consolidated_confidence,
                candidate_source_reliability=cand_rel,
                consolidated_source_reliability=cons_rel,
                reason="conflicting claims on the same subject/relation",
            )

        # IRRELEVANT — nothing in common.
        return ContradictionDecision(
            CLASS_IRRELEVANT, candidate_id, subject, predicate, object,
            consolidated_label=consolidated_label,
            consolidated_confidence=consolidated_confidence,
            candidate_source_reliability=cand_rel,
            consolidated_source_reliability=cons_rel,
            reason="no semantic overlap with consolidated knowledge",
        )
