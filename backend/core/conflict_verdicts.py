"""Effective conflict verdict of a PERSISTED candidate — read-only.

A candidate whose ``state`` is ``"conflicting"`` carries a *historical*
verdict. The semantics that produced it may since have been superseded: before
the R6/R7 conflict-semantics epic (2026-09-25) ``core.contradiction_classifier``
treated **any** same-subject/same-predicate pair with a different object as a
contradiction, while the certified detector (:mod:`core.conflict_semantics`)
decides by exclusivity, demonstrated disjointness and temporal overlap. A
multi-valued predicate such as ``is_a`` therefore stopped being a contradiction,
but the candidates judged under the old rule kept their persisted
``"conflicting"`` state.

Presenting those stale verdicts as current conflicts makes AEON state something
false: ``/ask`` answers "Conoscenza in conflitto" while the certified detector
says the two claims are compatible. This module answers one question, for every
read path, without mutating anything:

    is this candidate's persisted conflict STILL a conflict under the
    certified semantics?

Rules
-----
* A record carrying a verdict from the certified vocabulary
  (:class:`core.conflict_semantics.ConflictVerdict`) is trusted as-is: it was
  produced by the current detector.
* A legacy record (``CONTRADICT`` / ``CORRECT`` / ``EXTEND`` / no verdict) is
  **re-assessed** with :func:`core.conflict_semantics.assess_pair`, using the
  consolidated claim that the record itself preserved.
* Only ``CONFLICTING`` blocks. ``COMPATIBLE`` and ``NO_CONFLICT`` mean the two
  claims can both hold → the persisted conflict is superseded.
* Fail-safe: if re-assessment fails, **or the contradiction record itself is
  missing**, the persisted verdict is **kept**. An error (or absent evidence)
  must never be silently turned into "no conflict".

The module never writes: no candidate-store mutation, no KG write, no
persistence (INV-11 untouched).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.conflict_semantics import (
    ConflictVerdict,
    Proposition,
    assess_pair,
    proposition_from_candidate,
)

__all__ = [
    "CONFLICT_STATE_CONFLICTING",
    "CONFLICT_STATE_SUPERSEDED",
    "classify_candidate",
    "classify_candidates",
    "effective_conflict",
]

CONFLICT_STATE_CONFLICTING = "conflicting"
CONFLICT_STATE_SUPERSEDED = "superseded"

_CERTIFIED_VERDICTS = frozenset(v.value for v in ConflictVerdict)
_BLOCKING_VERDICT = ConflictVerdict.CONFLICTING.value


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Read a field from an object or a plain mapping, never raising."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _recorded_verdict(record: Any) -> str:
    value = _get(record, "verdict", "")
    text = str(value or "").strip().lower()
    return text if text in _CERTIFIED_VERDICTS else ""


def _existing_proposition(record: Any, candidate: Any) -> Optional[Proposition]:
    """The consolidated claim the contradiction record compared against.

    Legacy records preserve it as ``consolidated_label`` /
    ``consolidated_confidence``; a record that lost it cannot be re-assessed.
    """
    label = str(_get(record, "consolidated_label", "") or "").strip()
    if not label:
        return None
    return Proposition(
        subject=str(_get(record, "subject", "") or _get(candidate, "subject", "") or ""),
        predicate=str(_get(record, "predicate", "") or _get(candidate, "predicate", "") or ""),
        object=label,
        label=label,
        source=str(_get(record, "consolidated_source", "") or "consolidated"),
        confidence=float(_get(record, "consolidated_confidence", 0.0) or 0.0),
    )


def _candidate_proposition(candidate: Any) -> Proposition:
    if isinstance(candidate, dict):
        return Proposition(
            subject=str(candidate.get("subject", "") or ""),
            predicate=str(candidate.get("predicate", "") or ""),
            object=str(candidate.get("object", "") or ""),
            label=str(candidate.get("object", "") or ""),
            source=str(candidate.get("source", "") or ""),
            evidence=candidate.get("evidence"),
            provenance=candidate.get("provenance"),
            confidence=float(candidate.get("confidence", 0.0) or 0.0),
            ref_id=str(candidate.get("id", "") or ""),
        )
    return proposition_from_candidate(candidate)


def classify_candidate(candidate: Any, ontology: Any = None) -> Dict[str, Any]:
    """Classify one candidate's persisted contradictions (read-only).

    Returns a dict with:

    * ``state`` — ``conflicting`` / ``superseded``;
    * ``effective`` — True when at least one record still demonstrates a
      conflict under the certified semantics;
    * ``records`` — per-record outcome (``recorded`` vs ``reassessed``);
    * ``reproducible`` / ``superseded`` / ``undecided`` — record counts;
    * ``reason`` — the first blocking (or superseding) explanation.
    """
    records = list(_get(candidate, "contradictions", None) or [])
    if not records:
        # No preserved contradiction to re-assess: the persisted verdict
        # cannot be disproven, so it is KEPT (fail-safe). Erasing a conflict
        # because its evidence is missing would be fabrication in the opposite
        # direction.
        return {
            "state": CONFLICT_STATE_CONFLICTING,
            "effective": True,
            "records": [],
            "reproducible": 0,
            "superseded": 0,
            "undecided": 1,
            "reason": "persisted verdict without a preserved contradiction record",
        }

    candidate_prop: Optional[Proposition] = None
    outcomes: List[Dict[str, Any]] = []
    reproducible = superseded = undecided = 0
    blocking_reason = ""
    superseding_reason = ""

    for record in records:
        recorded = _recorded_verdict(record)
        if recorded:
            blocks = recorded == _BLOCKING_VERDICT
            outcomes.append({
                "source": "recorded",
                "label": str(_get(record, "label", "") or ""),
                "verdict": recorded,
                "blocks": blocks,
                "reason": str(_get(record, "reason", "") or ""),
            })
            if blocks:
                reproducible += 1
                blocking_reason = blocking_reason or str(_get(record, "reason", "") or "")
            else:
                superseded += 1
            continue

        existing = _existing_proposition(record, candidate)
        if existing is None:
            # No consolidated claim preserved: cannot be re-assessed. Keep the
            # persisted verdict (fail-safe) instead of erasing it.
            undecided += 1
            outcomes.append({
                "source": "unassessable",
                "label": str(_get(record, "label", "") or ""),
                "verdict": ConflictVerdict.UNKNOWN.value,
                "blocks": True,
                "reason": "contradiction record carries no consolidated claim",
            })
            continue

        try:
            if candidate_prop is None:
                candidate_prop = _candidate_proposition(candidate)
            assessment = assess_pair(
                existing.subject,
                existing.predicate,
                existing,
                candidate_prop,
                ontology=ontology,
            )
            verdict = assessment.verdict.value
            blocks = bool(assessment.blocks_consolidation) or verdict == _BLOCKING_VERDICT
            reason = str(getattr(assessment, "reason", "") or "")
        except Exception as exc:  # never suppress a conflict because of an error
            verdict = ConflictVerdict.UNKNOWN.value
            blocks = True
            reason = f"re-assessment failed: {type(exc).__name__}"
            blocking_reason = blocking_reason or reason
            outcomes.append({
                "source": "reassess_error",
                "label": str(_get(record, "label", "") or ""),
                "verdict": verdict,
                "blocks": blocks,
                "reason": reason,
            })
            undecided += 1
            continue

        outcomes.append({
            "source": "reassessed",
            "label": str(_get(record, "label", "") or ""),
            "verdict": verdict,
            "blocks": blocks,
            "reason": reason,
        })
        if blocks:
            reproducible += 1
            blocking_reason = blocking_reason or reason
        else:
            superseded += 1
            superseding_reason = superseding_reason or reason

    effective = reproducible > 0 or undecided > 0
    if effective:
        state = CONFLICT_STATE_CONFLICTING
        reason = blocking_reason
    else:
        state = CONFLICT_STATE_SUPERSEDED
        reason = superseding_reason

    return {
        "state": state,
        "effective": effective,
        "records": outcomes,
        "reproducible": reproducible,
        "superseded": superseded,
        "undecided": undecided,
        "reason": reason,
    }


def effective_conflict(candidate: Any, ontology: Any = None) -> bool:
    """True only when the candidate's conflict is still demonstrated today."""
    return bool(classify_candidate(candidate, ontology=ontology)["effective"])


def classify_candidates(candidates: Any, ontology: Any = None) -> Dict[str, Any]:
    """Aggregate classification for candidates already in the ``conflicting`` state."""
    effective = superseded = undecided = 0
    for candidate in candidates or []:
        if str(_get(candidate, "state", "") or "") != CONFLICT_STATE_CONFLICTING:
            continue
        outcome = classify_candidate(candidate, ontology=ontology)
        if outcome["effective"]:
            effective += 1
        else:
            superseded += 1
        undecided += int(outcome["undecided"])
    return {
        "conflicting_effective": effective,
        "conflicting_superseded": superseded,
        "conflicting_undecided": undecided,
    }
