"""FASE 41 (data-producing): shared per-strategy evidence normalization.

Turns each producer's real output (ReasoningTrace / ReasoningOutput) into
IDENTICAL semantic quantities on the SAME 0..1 scale, so the FASE 40 missing
signals become runtime-produced and cross-strategy comparable:

  - strategy_confidence      (M1: real per-strategy confidence; RE is no longer
                              an answer-builder constant)
  - supporting_evidence      (M2: REASONING_ENGINE now emits evidence like MD)
  - knowledge_gaps           (M2: RE now recognizes its gaps instead of None)
  - evidence_units           (structured per-unit {text, confidence})
  - entity_match_certainty   (M3, shared scale and semantics)
  - relation_match_certainty (M3, shared scale and semantics)

M3 certainty = the REAL confidence of the strategy's OWN evidence unit that (a)
references a query concept (entity) or (b) asserts a relation among concepts.
Computed by ONE deterministic function for both strategies, so the values are
same-scale and same-semantics BY CONSTRUCTION (the property FASE 40 proved
missing). No ranking / threshold / selection formula is touched.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.reasoning_module import _meaningful_tokens  # shared deterministic tokenizer

RELATION_MARKERS: tuple = (
    "\u2192", "->", "è un", "è una", "e' un", "e' una", "e un", "e una",
    "is a", "is_a", "relation:", "relazione", "sono ", "appartiene", "categoria",
)


def _concept_tokens(concepts: Optional[List[str]], query: Optional[str]) -> set:
    toks = set(_meaningful_tokens(query or ""))
    for c in concepts or []:
        c = (c or "").strip().lower()
        if len(c) >= 3 and " " not in c:
            toks.add(c)
    return toks


def _strategy_confidence(output: Any) -> float:
    if output is None:
        return 0.0
    if hasattr(output, "overall_confidence"):
        value = output.overall_confidence
    elif hasattr(output, "confidence"):
        value = output.confidence
    else:
        return 0.0
    try:
        return round(float(value or 0.0), 4)
    except (TypeError, ValueError):
        return 0.0


def _evidence_units(output: Any) -> List[Dict[str, Any]]:
    if output is None:
        return []
    units = getattr(output, "evidence_units", None)
    if units:
        return [dict(u) for u in units[:5]]
    if hasattr(output, "inferences"):
        return [
            {
                "text": (getattr(i, "conclusion", "") or "")[:100],
                "confidence": round(float(getattr(i, "confidence", 0.0) or 0.0), 4),
                "type": getattr(i, "reasoning_type", ""),
                "level": getattr(i, "justification_level", ""),
            }
            for i in (output.inferences or [])[:5]
        ]
    return []


def _supporting_evidence(output: Any) -> Optional[List[str]]:
    if output is None:
        return None
    se = getattr(output, "supporting_evidence", None)
    if se:
        return [str(e)[:120] for e in se[:5]]
    if hasattr(output, "inferences"):
        return [
            f"[{getattr(i, 'justification_level', '')}] {getattr(i, 'conclusion', '')}"
            for i in (output.inferences or [])[:5]
        ]
    return None


def _knowledge_gaps(output: Any) -> Optional[List[str]]:
    if output is None:
        return None
    gaps = getattr(output, "knowledge_gaps", None)
    if gaps:
        return [str(g)[:120] for g in gaps[:5]]
    if hasattr(output, "inferences") and not (output.inferences or []):
        status = getattr(output, "status", "no_inference_found")
        return [f"{status}: no relational inference produced"]
    return None


def shared_certainties(units: List[Dict[str, Any]],
                       concept_tokens: set) -> Dict[str, float]:
    """M3 — SAME computation for both strategies.

    entity_match_certainty   = max confidence of units referencing a query concept
    relation_match_certainty = max confidence of units that also assert a relation
    (0.0 when no such unit exists — documented, not fabricated).
    """
    entity_best, relation_best = 0.0, 0.0
    for u in units:
        text = (u.get("text") or "").lower()
        try:
            conf = float(u.get("confidence") or 0.0)
        except (TypeError, ValueError):
            continue
        hits = concept_tokens & _meaningful_tokens(text)
        if not hits:
            continue
        entity_best = max(entity_best, conf)
        if any(m in text for m in RELATION_MARKERS):
            relation_best = max(relation_best, conf)
    return {
        "entity_match_certainty": round(entity_best, 4),
        "relation_match_certainty": round(relation_best, 4),
    }


def adapt(output: Any, query: str, concepts: Optional[List[str]] = None) -> Dict[str, Any]:
    units = _evidence_units(output)
    c_tokens = _concept_tokens(concepts, query)
    cert = shared_certainties(units, c_tokens)
    return {
        "strategy_confidence": _strategy_confidence(output),
        "supporting_evidence": _supporting_evidence(output),
        "knowledge_gaps": _knowledge_gaps(output),
        "evidence_units": units,
        "entity_match_certainty": cert["entity_match_certainty"],
        "relation_match_certainty": cert["relation_match_certainty"],
    }
