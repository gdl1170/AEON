"""Metacontroller (G): observe real runtime outcomes → feed policy evidence.

Bridges the real runtime gap: the reasoning-policy store accepts measured
outcomes (`record_outcome`) but nothing at runtime ever classifies a response
into success/failure and feeds it — so strategy reordering never triggers on
observed failure. This module:

  - classifies a real ask outcome from ITS mode + confidence (the actual
    ResponseModeSelector thresholds), never from fabricated signals;
  - if a policy engine is wired, records the classified outcome the same way
    the router already records comparison evidence (real preference drift);
  - keeps an observable decision ledger of switch requests that are grounded
    in measured evidence only.

Honesty invariants:
  - `classify()` returns sign/quality deriving ONLY from the observed mode and
    confidence. No LLM, no fake GT, no invented outcomes.
  - When the mode does not map to a measurable failure/success (exploratory,
    or no signal), quality stays 0.0 and sign is None — never guessed.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.cognitive.response_modes import ResponseMode

log = logging.getLogger("aeon")

# Real ResponseModeSelector thresholds (must stay aligned with that class).
_HIGH_THRESHOLD = 0.70
_MEDIUM_THRESHOLD = 0.40
_LOW_THRESHOLD = 0.15

# A switch request requires this many consecutive *measured* failures of the
# currently-preferred strategy before the metacontroller emits it.
_MIN_FAILURE_RUN = 2

_SUCCESS_QUALITY = 0.85
_FAILURE_QUALITY = 0.15
_NEUTRAL_QUALITY = 0.0


@dataclass
class OutcomeClassification:
    """What one real ask outcome means. Never fabricated."""

    strategy: str
    mode: str
    confidence: float
    sign: Optional[str]      # "success" / "failure" / None (unmeasurable)
    quality: float           # 0.0 when unmeasurable
    evidence_strength: float  # 0.0 = no evidence, 1.0 = confidently measured
    grounded: bool           # True iff measured from a real mode/confidence
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "strategy": self.strategy,
            "mode": self.mode,
            "confidence": round(float(self.confidence), 4),
            "sign": self.sign,
            "quality": round(float(self.quality), 4),
            "evidence_strength": round(float(self.evidence_strength), 4),
            "grounded": self.grounded,
            "reason": self.reason,
        }


@dataclass
class SwitchDecision:
    """A strategy-switch request, present only when measurable failures prove
    the preferred strategy is underperforming."""

    context: str
    current_strategy: str
    suggested_strategy: str
    failure_run: int
    evidence: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "context": self.context,
            "current_strategy": self.current_strategy,
            "suggested_strategy": self.suggested_strategy,
            "failure_run": self.failure_run,
            "evidence": list(self.evidence),
        }


class Metacontroller:
    """Watch real ask outcomes and (when wired) translate measured failures
    into policy evidence and switch requests.

    policy may be None: the metacontroller still classifies and journals, but
    never invents evidence — the ledger documents that recording was skipped.
    """

    def __init__(
        self,
        policy: Optional[Any] = None,
        min_failure_run: int = _MIN_FAILURE_RUN,
        high_threshold: float = _HIGH_THRESHOLD,
        medium_threshold: float = _MEDIUM_THRESHOLD,
        low_threshold: float = _LOW_THRESHOLD,
    ):
        self._policy = policy
        self._min_failure_run = max(1, int(min_failure_run))
        self._high = high_threshold
        self._medium = medium_threshold
        self._low = low_threshold
        self._decisions: List[SwitchDecision] = []
        # context -> rolling strategy failure runs (real measured only)
        self._failures: Dict[str, Dict[str, int]] = {}
        self._journal: List[Dict[str, Any]] = []

    # ── classification (read-only, honest) ────────────────────────────

    def classify(self, strategy: str, mode: str,
                 confidence: float) -> OutcomeClassification:
        """Classify one real ask outcome from its mode + confidence.

        Mode is authoritative and never fabricated: NO_KNOWLEDGE at or below
        the low threshold is the only measured FAILURE; HIGH at/above the high
        threshold is a measured SUCCESS; everything else is unmeasurable
        (quality 0.0, sign None) — never guessed.
        """
        confidence = max(0.0, min(1.0, float(confidence or 0.0)))
        mode = (mode or "").lower().strip()
        if mode == ResponseMode.NO_KNOWLEDGE.value and confidence <= self._low:
            return OutcomeClassification(
                strategy=strategy, mode=mode, confidence=confidence,
                sign="failure", quality=_FAILURE_QUALITY,
                evidence_strength=1.0, grounded=True,
                reason=f"mode={mode} conf={confidence:.2f}<=low={self._low:.2f}",
            )
        if mode == ResponseMode.HIGH_CONFIDENCE.value and confidence >= self._high:
            return OutcomeClassification(
                strategy=strategy, mode=mode, confidence=confidence,
                sign="success", quality=_SUCCESS_QUALITY,
                evidence_strength=1.0, grounded=True,
                reason=f"mode={mode} conf={confidence:.2f}>=high={self._high:.2f}",
            )
        return OutcomeClassification(
            strategy=strategy, mode=mode, confidence=confidence,
            sign=None, quality=_NEUTRAL_QUALITY, evidence_strength=0.0,
            grounded=False,
            reason=f"mode={mode} conf={confidence:.2f} unmeasurable",
        )

    # ── observation ───────────────────────────────────────────────────

    def observe(self, context: str, strategy: str, mode: str,
                confidence: float) -> OutcomeClassification:
        """Feed one real outcome. If a policy is wired, record the measured
        outcome so the strategy preference can genuinely drift; otherwise
        journal that recording was skipped (never fabricate)."""
        c = self.classify(strategy, mode, confidence)
        context = (context or "general").strip() or "general"
        ckey = c.to_dict()
        ckey["context"] = context
        ckey["t"] = time.time()
        self._journal.append(ckey)

        if c.grounded and c.sign == "failure":
            run = self._failures.setdefault(context, {}).get(c.strategy, 0) + 1
            self._failures.setdefault(context, {})[c.strategy] = run
        elif c.sign in (None, "success"):
            self._failures.setdefault(context, {}).pop(c.strategy, None)

        if self._policy is not None and getattr(
                self._policy, "record_outcome", None) and c.grounded:
            try:
                self._policy.record_outcome(
                    context, c.strategy, sign=c.sign, quality=c.quality,
                    source_id="metacontroller",
                )
            except Exception:
                log.debug("metacontroller: record_outcome failed", exc_info=True)
        return c

    # ── switch requests (evidence-gated) ──────────────────────────────

    def suggest_switch(self, context: str) -> Optional[SwitchDecision]:
        """Emit a switch request only when the current preferred strategy has a
        real measured failure run >= minimum and an alternative with real
        evidence is preferred by policy. Returns None when unproven."""
        context = (context or "general").strip() or "general"
        if self._policy is None or not hasattr(self._policy, "preferred_order"):
            return None
        try:
            order = self._policy.preferred_order(context)
        except Exception:
            return None
        if not order:
            return None
        current = order[0]
        run = self._failures.get(context, {}).get(current, 0)
        if run < self._min_failure_run:
            return None
        # find the best evidence-backed alternative strictly better
        best_alt = None
        best_pref = -1.0
        for s in order[1:]:
            try:
                pref = self._policy.strategy_preference(context, s)
            except Exception:
                pref = None
            if pref is None:
                continue
            if pref > best_pref:
                best_pref = pref
                best_alt = s
        if best_alt is None or best_pref < 0.5:
            return None
        decision = SwitchDecision(
            context=context, current_strategy=current,
            suggested_strategy=best_alt, failure_run=run,
            evidence=[self._journal[-1]] if self._journal else [],
        )
        self._decisions.append(decision)
        return decision

    # ── observability ────────────────────────────────────────────────

    def journal(self, limit: int = 50) -> List[Dict[str, Any]]:
        return list(self._journal[-limit:])

    def decisions(self) -> List[Dict[str, Any]]:
        return [d.to_dict() for d in self._decisions]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "min_failure_run": self._min_failure_run,
            "journal_len": len(self._journal),
            "failures": {k: v for k, v in self._failures.items()},
            "decisions": self.decisions(),
        }
