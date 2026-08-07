from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from core.utils import safe_confidence
from .answer_type_validator import AnswerTypeValidator
from .coherence_checker import CoherenceChecker
from .confidence_gate import ConfidenceGate
from .models import (
    AnswerType,
    AnswerTypeValidation,
    CoherenceVerdict,
    GroundedItem,
    GroundingResult,
    RelevanceScore,
)
from .relevance_filter import RelevanceFilter

log = logging.getLogger("aeon")

_RELEVANCE_THRESHOLD = 0.30


class GroundingEngine:
    """Knowledge Grounding Layer.

    Orchestrates:
    1. Relevance scoring (semantic + intent + topic + source + usefulness)
    2. Answer type validation (expected type vs retrieved content)
    3. Fact coherence checking (domain, values, contradictions)
    4. Confidence gating (threshold-based acceptance)

    Pipeline:
        mem_items → relevance_filter → answer_type_validator
            → coherence_checker → confidence_gate → grounded_items
    """

    def __init__(self, relevance_filter: Optional[RelevanceFilter] = None,
                 answer_validator: Optional[AnswerTypeValidator] = None,
                 coherence_checker: Optional[CoherenceChecker] = None,
                 confidence_gate: Optional[ConfidenceGate] = None):
        self._relevance_filter = relevance_filter or RelevanceFilter()
        self._answer_validator = answer_validator or AnswerTypeValidator()
        self._coherence_checker = coherence_checker or CoherenceChecker()
        self._confidence_gate = confidence_gate or ConfidenceGate()

    def ground(self, query: str, items: List[Any]) -> GroundingResult:
        """Run full grounding pipeline on retrieved items.

        Args:
            query: Original user query.
            items: Retrieved memory/knowledge items (already pre-filtered).

        Returns:
            GroundingResult with accepted, rejected, metrics, and explanation.
        """
        start = time.time()
        q_lower = query.lower().strip()

        # Step 1: Analyze expected answer type and domain
        answer_type = self._answer_validator.analyze_query(query)
        expected = answer_type.expected
        domain = answer_type.domain

        # Step 2: Score and validate each item
        grounded: List[GroundedItem] = []
        keywords = self._extract_keywords(query)

        for item in items:
            content = getattr(item, 'content', '') or ''
            source = getattr(item, 'source', '') or ''

            # 2a. Relevance score
            relevance = self._relevance_filter.score(
                item=item,
                query=query,
                query_lower=q_lower,
                keywords=keywords,
                intent=expected,
                domain=domain,
            )

            # 2b. Answer type validation
            type_ok, type_reason = self._answer_validator.validate_item(
                item, expected, domain)

            # 2c. Fact coherence check
            coherence = self._coherence_checker.check(
                query, item, expected, domain)

            # 2d. Combine into grounded confidence
            grounded_conf = self._compute_grounded_confidence(
                relevance, coherence, type_ok)

            # 2e. Confidence gate
            gate_verdict = self._confidence_gate.evaluate(grounded_conf)

            # 2f. Final acceptance decision
            accepted = self._decide_acceptance(
                relevance.final, coherence, type_ok, gate_verdict)

            rejection_reason = ""
            if not accepted:
                rejection_reason = self._build_rejection_reason(
                    relevance, coherence, type_ok, gate_verdict, type_reason)

            grounded.append(GroundedItem(
                item=item,
                relevance_score=relevance,
                coherence=coherence,
                grounded_confidence=grounded_conf,
                accepted=accepted,
                rejection_reason=rejection_reason,
            ))

        # Step 3: Separate accepted and rejected
        accepted_items = [g.item for g in grounded if g.accepted]
        rejected_items = [g for g in grounded if not g.accepted]

        # Step 4: Compute aggregate metrics
        total = len(grounded)
        n_accepted = len(accepted_items)
        n_rejected = len(rejected_items)

        grounding_conf = (
            sum(g.grounded_confidence for g in grounded) / max(total, 1)
            if grounded else 0.0
        )

        hallucination_risk = n_rejected / max(total, 1)
        precision = n_accepted / max(total, 1)
        coherence_scores = [
            g.coherence.confidence for g in grounded if not g.coherence.valid
        ]
        fact_coherence = (
            1.0 - (sum(1 - c for c in coherence_scores) / max(total, 1))
            if grounded else 1.0
        )
        source_scores = [
            safe_confidence(g.relevance_score.source_quality)
            for g in grounded if g.accepted
        ]
        src_rel = (
            sum(source_scores) / max(len(source_scores), 1)
            if source_scores else 0.0
        )

        explanation = self._build_explanation(
            answer_type, accepted_items, rejected_items, grounded)

        elapsed = time.time() - start
        log.debug(
            f"Grounding: type={answer_type.expected.value}, domain={domain}, "
            f"accepted={n_accepted}/{total}, confidence={grounding_conf:.2f}, "
            f"hallucination_risk={hallucination_risk:.2f}, "
            f"elapsed={elapsed*1000:.1f}ms"
        )

        return GroundingResult(
            grounded_items=grounded,
            accepted_items=accepted_items,
            rejected_items=rejected_items,
            answer_type=answer_type,
            grounding_confidence=grounding_conf,
            hallucination_risk=hallucination_risk,
            knowledge_retrieval_precision=precision,
            rejected_ratio=hallucination_risk,
            fact_coherence_score=fact_coherence,
            source_relevance_score=src_rel,
            explanation=explanation,
        )

    def _compute_grounded_confidence(self, relevance: RelevanceScore,
                                      coherence,
                                      type_ok: bool) -> float:
        c = relevance.final * 0.5
        c += coherence.confidence * 0.3
        c += (1.0 if type_ok else 0.0) * 0.2
        return max(0.0, min(1.0, c))

    def _decide_acceptance(self, relevance_score: float, coherence,
                            type_ok: bool, gate_verdict: str) -> bool:
        if gate_verdict == "reject":
            return False
        if relevance_score < _RELEVANCE_THRESHOLD:
            return False
        if not type_ok:
            return False
        if not coherence.valid and coherence.verdict in (
            CoherenceVerdict.IMPOSSIBLE_VALUE,
            CoherenceVerdict.DOMAIN_MISMATCH,
        ):
            return False
        return True

    def _build_rejection_reason(self, relevance, coherence, type_ok: bool,
                                 gate_verdict: str, type_reason: str) -> str:
        reasons = []
        if relevance.final < _RELEVANCE_THRESHOLD:
            reasons.append(f"low_relevance({relevance.final:.2f})")
        if not type_ok:
            reasons.append(f"type_mismatch({type_reason})")
        if not coherence.valid:
            reasons.append(f"coherence_fail({coherence.verdict.value})")
        if gate_verdict == "reject":
            reasons.append("confidence_below_threshold")
        return "; ".join(reasons) if reasons else "unknown"

    def _extract_keywords(self, query: str) -> List[str]:
        import re as _re
        stop_words = {
            "il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
            "dei", "degli", "delle", "un", "uno", "una", "con", "su",
            "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
            "the", "a", "an", "is", "are", "was", "were", "do", "does",
            "what", "which", "how", "where", "when", "why", "di", "a",
            "da", "in", "e", "è", "non", "se", "mi", "ti", "si",
        }
        words = query.lower().split()
        keywords = []
        for w in words:
            clean = _re.sub(r'[^a-zA-Zàèéìíòóùú]', '', w)
            if len(clean) > 2 and clean not in stop_words:
                keywords.append(clean)
        return keywords

    def _build_explanation(self, answer_type: AnswerTypeValidation,
                            accepted: List, rejected: List,
                            grounded: List) -> str:
        parts = []
        parts.append(f"expected answer type: {answer_type.expected.value}")
        if answer_type.domain != "unknown":
            parts.append(f"domain: {answer_type.domain}")
        parts.append(f"{len(accepted)} items accepted")
        if rejected:
            parts.append(f"{len(rejected)} items rejected")
        return " | ".join(parts)
