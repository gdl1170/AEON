from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from .models import CausalRelation, CausalReasoningTrace, CausalVerification

log = logging.getLogger("aeon")


class CausalValidator:
    """Validates causal reasoning outputs before they reach the answer planner.

    Checks:
    A. Domain consistency — knowledge domain matches query domain
    B. Causal completeness — chain has cause + mechanism + effect
    C. Contradiction detection — cause and effect are not contradictory
    """

    def __init__(self, knowledge_validation: Optional[Any] = None):
        self._knowledge_validation = knowledge_validation

    def validate_chain(self, trace: CausalReasoningTrace,
                       domain_result: Any = None,
                       rejected_knowledge: Optional[List[str]] = None
                       ) -> CausalReasoningTrace:
        """Validate a causal reasoning trace and update its verification status."""
        if not trace.causal_chain and not trace.conclusion:
            trace.verification = CausalVerification.INSUFFICIENT
            trace.reason = "No causal chain or conclusion produced"
            return trace

        # A. Domain consistency
        domain_ok, domain_msg = self._check_domain_consistency(
            trace, domain_result, rejected_knowledge)
        if not domain_ok:
            trace.verification = CausalVerification.INSUFFICIENT
            trace.reason = domain_msg
            trace.confidence = max(0.0, trace.confidence * 0.3)
            return trace

        # B. Causal completeness
        completeness_ok, completeness_msg, depth = self._check_causal_completeness(trace)
        if not completeness_ok:
            trace.verification = CausalVerification.SPECULATIVE
            trace.reason = completeness_msg
            trace.confidence = max(0.0, trace.confidence * 0.5)
            return trace

        # C. Contradiction detection
        contradiction_ok, contradiction_msg = self._check_contradictions(trace)
        if not contradiction_ok:
            trace.verification = CausalVerification.CONTRADICTION
            trace.reason = contradiction_msg
            trace.confidence = 0.0
            return trace

        trace.verification = CausalVerification.CONFIRMED
        trace.reason = (
            f"Causal chain validated: domain={trace.domain}, "
            f"depth={depth}, confidence={trace.confidence:.2f}"
        )
        return trace

    def _check_domain_consistency(
        self, trace: CausalReasoningTrace,
        domain_result: Any,
        rejected_knowledge: Optional[List[str]]
    ) -> Tuple[bool, str]:
        if domain_result is not None:
            expected_domain = getattr(domain_result, 'domain', '')
            if expected_domain and expected_domain != "unknown":
                if trace.domain and trace.domain != expected_domain:
                    return (False,
                            f"Domain mismatch: query domain='{expected_domain}', "
                            f"causal domain='{trace.domain}'")

        if rejected_knowledge and len(rejected_knowledge) > 3:
            return (False,
                    f"INVALID_DOMAIN: {len(rejected_knowledge)} items rejected "
                    f"as wrong domain")

        return True, ""

    def _check_causal_completeness(
        self, trace: CausalReasoningTrace
    ) -> Tuple[bool, str, int]:
        chain = trace.causal_chain
        if not chain:
            return False, "Missing causal chain", 0

        depth = len(chain)
        if depth < 2:
            return False, f"Causal chain too shallow (depth={depth}, need ≥2)", depth

        if not trace.conclusion:
            return False, "Missing conclusion", depth

        if trace.confidence < 0.3:
            return False, f"Confidence too low ({trace.confidence:.2f})", depth

        return True, "", depth

    def _check_contradictions(
        self, trace: CausalReasoningTrace
    ) -> Tuple[bool, str]:
        chain = trace.causal_chain
        if not chain:
            return True, ""

        # Known impossible cause-effect pairs
        _KNOWN_CONTRADICTIONS = [
            ("terremoto", "luna"),
            ("ghiaccio", "calore estremo"),
            ("cielo blu", "notturno"),
            ("wifi", "cavo fisico"),
        ]

        for cause_str, effect_str in _KNOWN_CONTRADICTIONS:
            chain_text = " ".join(chain).lower()
            if cause_str in chain_text and effect_str in chain_text:
                return (False,
                        f"Contradiction detected: '{cause_str}' and "
                        f"'{effect_str}' are incompatible")

        return True, ""
