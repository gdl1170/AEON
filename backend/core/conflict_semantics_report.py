"""R6/R7 — semantic conflict buckets for the "what I learned" report.

Four DISTINCT knowledge positions, never collapsed into a single number
(R10): a demonstrated contradiction is not the same as an unresolved
suspicion, and compatible multi-valued knowledge is not a conflict at all.

This module is read-only: it derives buckets and metrics from persisted
state and never writes to the KG, the candidate store, or any other
artifact (INV-11: no new KG writer).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.conflict_semantics import ConflictAssessment, ConflictVerdict


def _iter_candidates(candidates: Any) -> List[Any]:
    if candidates is None:
        return []
    all_fn = getattr(candidates, "all", None)
    if callable(all_fn):
        try:
            return list(all_fn() or [])
        except Exception:
            return []
    if isinstance(candidates, (list, tuple)):
        return list(candidates)
    return []


def _edge_object(edge: Any) -> Optional[str]:
    for attr in ("object", "target_label", "object_label", "target"):
        value = getattr(edge, attr, None)
        if isinstance(value, str) and value:
            return value
    return None


def _edge_relation(edge: Any) -> str:
    return str(getattr(edge, "relation_type", "") or "")


def _provenance_view(value: Any) -> Any:
    """Provenance may legitimately be a dict, a pair, or a scalar: never
    coerce it with dict() (that raises on non-mapping provenance)."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, (list, tuple)):
        return list(value)
    return {"origin": str(value)}


def _conflict_view(assessment: Any) -> Dict[str, Any]:
    """Compact, bucket-specific view of one assessment."""
    return {
        "subject": getattr(getattr(assessment, "claim_a", None), "subject", None),
        "predicate": getattr(assessment, "predicate", None),
        "existing": getattr(getattr(assessment, "claim_a", None), "object", None),
        "candidate": getattr(getattr(assessment, "claim_b", None), "object", None),
        "verdict": assessment.verdict.value,
        "exclusivity": assessment.exclusivity.value,
        "object_relation": assessment.object_relation.value,
        "temporal": assessment.temporal.value,
        "reason": assessment.reason,
        "evidence_a": list(assessment.evidence_a or []),
        "evidence_b": list(assessment.evidence_b or []),
        "provenance_a": _provenance_view(assessment.provenance_a),
        "provenance_b": _provenance_view(assessment.provenance_b),
        "blocks_consolidation": bool(assessment.blocks_consolidation),
    }


def conflict_bucket_report(
    *,
    kg: Any = None,
    candidates: Any = None,
    acquisition: Any = None,
    ontology: Any = None,
) -> Dict[str, Any]:
    """Buckets + metrics for the R6/R7 semantic conflict resolver.

    Returns a report whose bucket sizes are honest: only assessments that
    were actually evaluated are counted, so an empty store yields zero
    rather than an invented denominator.
    """
    from core.conflict_semantics import ConflictMetrics

    if ontology is None and acquisition is not None:
        ontology = getattr(acquisition, "_ontology", None)

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "conflicting": [],
        "potential_conflicts": [],
        "compatible": [],
        "rejected": [],
    }
    metrics = ConflictMetrics()

    assessor = getattr(acquisition, "_assess_candidate_edges", None) if acquisition else None
    if callable(assessor):
        for candidate in _iter_candidates(candidates):
            try:
                assessments = assessor(candidate) or []
            except Exception:
                continue
            for assessment in assessments:
                if not isinstance(assessment, ConflictAssessment):
                    continue
                verdict = assessment.verdict
                metrics.record(assessment)
                if verdict is ConflictVerdict.CONFLICTING:
                    buckets["conflicting"].append(_conflict_view(assessment))
                elif verdict is ConflictVerdict.POTENTIAL_CONFLICT:
                    buckets["potential_conflicts"].append(_conflict_view(assessment))
                elif verdict in (ConflictVerdict.COMPATIBLE,
                                 ConflictVerdict.NO_CONFLICT):
                    buckets["compatible"].append(_conflict_view(assessment))

    # "rejected" = candidates the pipeline actually refused, with the
    # reason preserved (R10: refusal is a distinct position, not a bucket
    # to be folded into conflicts).
    for candidate in _iter_candidates(candidates):
        if str(getattr(candidate, "state", "")) == "rejected":
            buckets["rejected"].append({
                "candidate_id": getattr(candidate, "id", None),
                "subject": getattr(candidate, "subject", None),
                "predicate": getattr(candidate, "predicate", None),
                "object": getattr(candidate, "object", None),
                "state": getattr(candidate, "state", None),
                "verdict": ConflictVerdict.UNKNOWN.value,
                "reason": getattr(candidate, "state_reason", None)
                           or getattr(candidate, "reason", None) or "rejected",
            })

    counts = {name: len(items) for name, items in buckets.items()}
    metrics_report = metrics.as_dict()
    return {
        "buckets": {name: items[:50] for name, items in buckets.items()},
        "counts": counts,
        "totals": {
            "assessed": metrics_report["comparisons"],
            "blocking": counts["conflicting"],
            "kg_nodes": len(getattr(kg, "nodes", {}) or {}) if kg is not None else 0,
            "kg_edges": len(getattr(kg, "edges", []) or []) if kg is not None else 0,
        },
        "metrics": metrics_report,
    }
