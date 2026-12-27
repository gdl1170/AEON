"""Deterministic, evidence-backed outcome assessment for strategy comparison.

Replaces the verbosity-centric reading of "quality" with an assessment derived
from evidence the runtime ALREADY produces (FASE 41 adapter / StrategyOutcome):

  - entity_match_certainty / relation_match_certainty (real producer confidence
    of the matched evidence unit, same scale for both strategies);
  - supporting_evidence count vs knowledge_gaps count;
  - confidence_after (real producer confidence);
  - KG relation/entity support (deterministic GT materialisation);
  - outcome structure (has a real conclusion / units).

Every component is real runtime data. Nothing is a new arbitrary score: the
assessment is a READ-ONLY interpretation used to explain WHY one strategy won,
while the ranking/verdict authority stays with `StrategyComparison._compute_verdict`
and `ReasoningPolicyStore`. No threshold/budget/policy gate is touched.
"""
from __future__ import annotations

from typing import Any, Dict


def _n(v: Any) -> int:
    return len(v) if isinstance(v, (list, tuple)) else (0 if v is None else int(v))


def assess(outcome: Any) -> Dict[str, Any]:
    """Produce an evidence-backed assessment for one StrategyOutcome.

    Reads ONLY fields the runtime actually persists (FASE 41 adapter on
    StrategyOutcome): real producer confidence, shared-scale
    entity/relation match certainty, supporting_evidence, knowledge_gaps.
    No inferred boolean is fabricated; a missing strand simply scores 0.
    """
    if outcome is None:
        return {"assessment": "no_outcome", "score": 0.0,
                "evidence": {"confidence": 0.0, "relation_match_certainty": 0.0,
                             "entity_match_certainty": 0.0, "supporting_evidence_n": 0,
                             "knowledge_gaps_n": 0, "support_strands": 0,
                             "relational": False}}

    if isinstance(outcome, dict):
        outcome_dict = outcome
    elif hasattr(outcome, "to_dict"):
        outcome_dict = outcome.to_dict()
    else:
        outcome_dict = {}

    # real producer confidence (M1) first — for REASONING_ENGINE this is the
    # trace's overall_confidence, NOT the answer-builder constant stored in
    # confidence_after. Fall back to confidence_after only for legacy records.
    confidence = float(outcome_dict.get("strategy_confidence") or 0.0)
    if confidence <= 0.0:
        confidence = float(outcome_dict.get("confidence_after") or 0.0)
    relation_cert = float(outcome_dict.get("relation_match_certainty") or 0.0)
    entity_cert = float(outcome_dict.get("entity_match_certainty") or 0.0)

    supporting_n = _n(outcome_dict.get("supporting_evidence"))
    gaps_n = _n(outcome_dict.get("knowledge_gaps"))

    # determinism: which independent evidence strands support the outcome
    support_strands = 0
    if supporting_n > 0:
        support_strands += 1
    if relation_cert > 0.0:
        support_strands += 1
    if entity_cert > 0.0:
        support_strands += 1
    if confidence >= 0.6:
        support_strands += 1

    gaps_penalty = min(1.0, gaps_n / 3.0)

    # evidence score in [0,1]: weighted strands, minus knowledge gaps. Same
    # formula for both strategies, so it is comparable by construction.
    score = round(max(0.0, min(1.0, 0.5 * support_strands / 3.0 + 0.5 * confidence - gaps_penalty)), 4)

    relational = bool(relation_cert > 0.0)
    has_knowledge_evidence = bool((supporting_n > 0) or (entity_cert > 0.0) or (relation_cert > 0.0))

    evidence = {
        "confidence": round(confidence, 4),
        "relation_match_certainty": relation_cert,
        "entity_match_certainty": entity_cert,
        "supporting_evidence_n": supporting_n,
        "knowledge_gaps_n": gaps_n,
        "support_strands": support_strands,
        "relational": relational,
    }

    if support_strands == 0 and gaps_n > 0:
        assessment = "unsupported"
    elif relational:
        assessment = "relationally_supported"
    elif supporting_n > 0 and gaps_n == 0:
        assessment = "evidence_supported"
    elif not has_knowledge_evidence:
        assessment = "no_evidence"
    else:
        assessment = "partially_supported"

    return {"assessment": assessment, "score": score, "evidence": evidence}


def compare(primary: Any, alternative: Any) -> Dict[str, Any]:
    """Evidence-backed comparison and decisive-vs-inconclusive explanation."""
    a_p = assess(primary)
    a_a = assess(alternative)

    if a_p["assessment"] == "no_outcome" and a_a["assessment"] == "no_outcome":
        winner = "inconclusive"
        reason = "neither outcome carries evaluable evidence"
    elif abs(a_p["score"] - a_a["score"]) < 1e-9:
        # tie-break by real support strands, then real confidence — never by
        # output length (verbosity is not evidence).
        p_strands = a_p["evidence"]["support_strands"]
        a_strands = a_a["evidence"]["support_strands"]
        if p_strands == a_strands:
            p_c = a_p["evidence"]["confidence"]
            a_c = a_a["evidence"]["confidence"]
            if p_c == a_c:
                # full tie on evidence AND confidence → not decisive
                winner = "inconclusive"
                reason = "identical evidence scores, strands and confidence"
            else:
                winner = "primary" if p_c > a_c else "alternative"
                reason = "confidence tie-break on identical support strands"
        else:
            winner = "primary" if p_strands > a_strands else "alternative"
            reason = "support-strand tie-break"
    else:
        winner = "primary" if a_p["score"] > a_a["score"] else "alternative"
        reason = "higher evidence-backing score"

    return {
        "primary_assessment": a_p,
        "alternative_assessment": a_a,
        "winner": winner,
        "reason": reason,
        "evidence_backed_winner": winner,
        # explanatory (read-only) context: why each side is supported or not
        "primary_strategy": (str(primary.strategy) if hasattr(primary, "strategy") else None),
        "alternative_strategy": (str(alternative.strategy) if hasattr(alternative, "strategy") else None),
        "evidence_delta": round(a_p["score"] - a_a["score"], 4),
        "primary_supported": a_p["evidence"]["support_strands"] > 0,
        "alternative_supported": a_a["evidence"]["support_strands"] > 0,
    }
