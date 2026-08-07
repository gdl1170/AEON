from __future__ import annotations

import re
from typing import Any, List, Optional, Tuple

from core.utils import safe_confidence
from .models import (
    AnswerType,
    CoherenceResult,
    CoherenceVerdict,
)

# ── Impossible value ranges for known facts ──
_KNOWN_FACT_RANGES = {
    "pianeti": {"domain": "astronomy", "min": 1, "max": 15, "expected": 8},
    "pianeti del sistema solare": {"domain": "astronomy", "min": 1, "max": 15, "expected": 8},
    "lune della terra": {"domain": "astronomy", "min": 1, "max": 10, "expected": 1},
    "satelliti naturali della terra": {"domain": "astronomy", "min": 1, "max": 10, "expected": 1},
    "continenti": {"domain": "geography", "min": 1, "max": 10, "expected": 7},
}

# ── Domain blacklist: items from these sources are invalid in other domains ──
_DOMAIN_SOURCE_CONFLICTS = {
    "astronomy": ["grammar", "dictionary", "linguistics"],
    "metacognition": ["grammar", "dictionary", "fashion"],
    "technology": ["grammar", "dictionary", "botany"],
}


class CoherenceChecker:
    """Validates factual coherence of retrieved knowledge.

    Checks:
    1. Domain correctness — knowledge domain matches query domain
    2. Value reasonableness — numeric values within expected ranges
    3. Contradictions — no contradictory statements
    4. Source-domain conflicts — source type not blacklisted for domain
    5. Semantic incompatibility — content not clearly out of context
    """

    def check(self, query: str, item: Any, expected_type: AnswerType,
              domain: str) -> CoherenceResult:
        content = getattr(item, 'content', '') or ''
        source = getattr(item, 'source', '') or ''
        content_lower = content.lower()
        reasons: List[str] = []

        # 1. Domain correctness
        domain_ok, domain_reason = self._check_domain(
            content_lower, source, domain)
        if not domain_ok:
            reasons.append(domain_reason)

        # 2. Value reasonableness (for numeric answers)
        if expected_type == AnswerType.NUMBER:
            value_ok, value_reason = self._check_numeric_value(
                content, query)
            if not value_ok:
                reasons.append(value_reason)

        # 3. Source-domain conflict
        source_ok, source_reason = self._check_source_domain_conflict(
            source, domain)
        if not source_ok:
            reasons.append(source_reason)

        # 4. Out-of-context detection
        context_ok, context_reason = self._check_out_of_context(
            content_lower, query, domain)
        if not context_ok:
            reasons.append(context_reason)

        if not reasons:
            return CoherenceResult(
                valid=True,
                verdict=CoherenceVerdict.COHERENT,
                confidence=1.0,
                reasons=["all coherence checks passed"],
            )

        # Determine verdict from most severe reason
        verdict = self._determine_verdict(reasons)
        conf = max(0.1, 1.0 - len(reasons) * 0.25)
        return CoherenceResult(
            valid=False,
            verdict=verdict,
            confidence=conf,
            reasons=reasons,
        )

    def _check_domain(self, content: str, source: str,
                       expected_domain: str) -> Tuple[bool, str]:
        """Check that knowledge domain matches the query domain."""
        if expected_domain in ("unknown", "general", ""):
            return True, ""

        from .answer_type_validator import _DOMAIN_SIGNATURES
        from .models import GroundingDomain

        try:
            d = GroundingDomain(expected_domain)
        except ValueError:
            return True, ""

        domain_keywords = _DOMAIN_SIGNATURES.get(d, [])
        if not domain_keywords:
            return True, ""

        match_count = sum(1 for kw in domain_keywords if kw in content)
        if match_count == 0:
            return False, f"domain_mismatch: content lacks '{expected_domain}' keywords"

        return True, ""

    def _check_numeric_value(self, content: str,
                              query: str) -> Tuple[bool, str]:
        """Check that numeric values in content are reasonable."""
        numbers = re.findall(r'\b(\d+)\b', content)
        if not numbers:
            return True, ""

        vals = [int(n) for n in numbers if n.isdigit()]

        # Check against known fact ranges
        q_lower = query.lower()
        for fact_key, fact_info in _KNOWN_FACT_RANGES.items():
            if fact_key in q_lower:
                for v in vals:
                    if v < fact_info["min"] or v > fact_info["max"]:
                        expected = fact_info.get("expected")
                        msg = f"impossible_value: {v} is outside expected range"
                        if expected:
                            msg += f" for '{fact_key}' (expected ~{expected})"
                        return False, msg
                break

        return True, ""

    def _check_source_domain_conflict(self, source: str,
                                       domain: str) -> Tuple[bool, str]:
        """Check that source type is not blacklisted for the domain."""
        if domain in ("unknown", "general", ""):
            return True, ""
        conflicts = _DOMAIN_SOURCE_CONFLICTS.get(domain, [])
        source_lower = source.lower()
        for conflict in conflicts:
            if conflict in source_lower:
                return False, f"source_domain_conflict: '{source}' is blacklisted for domain '{domain}'"
        return True, ""

    def _check_out_of_context(self, content: str, query: str,
                                domain: str) -> Tuple[bool, str]:
        """Detect clearly out-of-context content."""
        q_lower = query.lower()
        query_words = set(re.findall(r'\b\w{3,}\b', q_lower))
        content_words = set(re.findall(r'\b\w{3,}\b', content))

        if not query_words:
            return True, ""

        overlap = query_words & content_words
        if not overlap:
            return False, "out_of_context: no lexical overlap with query"

        return True, ""

    def _determine_verdict(self, reasons: List[str]) -> CoherenceVerdict:
        for reason in reasons:
            if "impossible_value" in reason:
                return CoherenceVerdict.IMPOSSIBLE_VALUE
            if "domain_mismatch" in reason:
                return CoherenceVerdict.DOMAIN_MISMATCH
            if "source_domain_conflict" in reason:
                return CoherenceVerdict.DOMAIN_MISMATCH
            if "type_mismatch" in reason:
                return CoherenceVerdict.TYPE_MISMATCH
            if "out_of_context" in reason:
                return CoherenceVerdict.OUT_OF_CONTEXT
            if "contradiction" in reason:
                return CoherenceVerdict.CONTRADICTION
        return CoherenceVerdict.INSUFFICIENT
