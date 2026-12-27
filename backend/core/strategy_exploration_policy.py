"""Strategy exploration policy.

Decides whether an alternative reasoning strategy may be explored
for a given query, without modifying the primary strategy,
the policy store, or the HTTP response.
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:  # annotation-only names; no runtime import
    from core.strategy_exploration_budget import StrategyExplorationBudget

log = logging.getLogger("aeon")

MIN_EVIDENCE_USES = 2
MAX_EXPLORATIONS_PER_REQUEST = 1
COOLDOWN_PER_STRATEGY = 60.0
COOLDOWN_GLOBAL = 300.0
STALE_EVIDENCE_SECONDS = 24 * 60 * 60


class StrategyExplorationDecision:
    """Result of an exploration authorization check."""

    __slots__ = (
        "authorized",
        "reason",
        "candidate_strategy",
        "budget_cost",
        "context",
        "cooldown_until",
        "confidence_requirement",
        "novelty_threshold",
        "trigger_metrics",
    )

    def __init__(
        self,
        authorized: bool,
        reason: str,
        candidate_strategy: str = "",
        budget_cost: float = 0.0,
        context: Optional[Dict[str, Any]] = None,
        cooldown_until: float = 0.0,
        confidence_requirement: float = 0.0,
        novelty_threshold: float = 0.0,
        trigger_metrics: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.authorized = authorized
        self.reason = reason
        self.candidate_strategy = candidate_strategy
        self.budget_cost = budget_cost
        self.context = context or {}
        self.cooldown_until = cooldown_until
        self.confidence_requirement = confidence_requirement
        self.novelty_threshold = novelty_threshold
        self.trigger_metrics = trigger_metrics or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "authorized": self.authorized,
            "reason": self.reason,
            "candidate_strategy": self.candidate_strategy,
            "budget_cost": self.budget_cost,
            "context": self.context,
            "cooldown_until": self.cooldown_until,
            "confidence_requirement": self.confidence_requirement,
            "novelty_threshold": self.novelty_threshold,
            "trigger_metrics": self.trigger_metrics,
        }


class StrategyExplorationPolicy:
    """Authorization policy for controlled strategy exploration.

    This component ONLY decides whether exploration is allowed.
    It does NOT select strategies, modify plans, mutate policy,
    or generate outcomes.
    """

    def __init__(self, budget: Optional["StrategyExplorationBudget"] = None) -> None:
        self._budget = budget
        self._last_exploration: Dict[str, float] = {}
        self._last_global_exploration = 0.0
        self._calibration: Any = None

    def set_calibration(self, registry: Any = None) -> None:
        """Wire a CalibrationRegistry (S7): live ECE tightens the uncertainty
        bar (0.85) once the system is well calibrated → LESS exploration."""
        self._calibration = registry

    def authorize(
        self,
        context: str,
        strategy_s0: str,
        alternatives: List[str],
        confidence: float,
        doubt: float,
        error: float,
        reasoning_quality: float,
        policy_evidence: Optional[Dict[str, Any]] = None,
        exploration_history: Optional[Dict[str, Any]] = None,
        novelty: float = 0.0,
        uncertainty: float = 0.0,
    ) -> StrategyExplorationDecision:
        """Return ALLOW or DENY with a machine-readable reason."""
        policy_evidence = policy_evidence or {}
        exploration_history = exploration_history or {}

        if not alternatives:
            return StrategyExplorationDecision(
                authorized=False,
                reason="NO_ALTERNATIVES",
                candidate_strategy="",
                context={"context": context, "strategy_s0": strategy_s0},
            )

        candidate = alternatives[0]
        trigger_metrics: Dict[str, Any] = {
            "confidence": confidence,
            "doubt": doubt,
            "error": error,
            "reasoning_quality": reasoning_quality,
            "novelty": novelty,
            "uncertainty": uncertainty,
        }

        # --- SAFE triggers ------------------------------------------------
        if doubt > 0.6:
            return StrategyExplorationDecision(
                authorized=True,
                reason="HIGH_DOUBT",
                candidate_strategy=candidate,
                context={"context": context, "strategy_s0": strategy_s0},
                trigger_metrics=trigger_metrics,
            )

        if confidence < 0.4:
            return StrategyExplorationDecision(
                authorized=True,
                reason="LOW_CONFIDENCE",
                candidate_strategy=candidate,
                context={"context": context, "strategy_s0": strategy_s0},
                trigger_metrics=trigger_metrics,
            )

        if uncertainty > self._uncertainty_bar():
            return StrategyExplorationDecision(
                authorized=True,
                reason="HIGH_UNCERTAINTY",
                candidate_strategy=candidate,
                context={"context": context, "strategy_s0": strategy_s0},
                trigger_metrics=trigger_metrics,
            )

        alt_evidence = policy_evidence.get(candidate, {})
        alt_uses = int(alt_evidence.get("uses") or 0)
        if alt_uses < MIN_EVIDENCE_USES:
            return StrategyExplorationDecision(
                authorized=True,
                reason="UNDER_EXPLORED_STRATEGY",
                candidate_strategy=candidate,
                context={
                    "context": context,
                    "strategy_s0": strategy_s0,
                    "alt_uses": alt_uses,
                },
                trigger_metrics=trigger_metrics,
            )

        alt_last = float(alt_evidence.get("last_outcome_at") or 0.0)
        if alt_last > 0.0 and (time.time() - alt_last) > STALE_EVIDENCE_SECONDS:
            return StrategyExplorationDecision(
                authorized=True,
                reason="STALE_EVIDENCE",
                candidate_strategy=candidate,
                context={
                    "context": context,
                    "strategy_s0": strategy_s0,
                    "alt_last_outcome_at": alt_last,
                },
                trigger_metrics=trigger_metrics,
            )

        s0_evidence = policy_evidence.get(strategy_s0, {})
        s0_quality = float(s0_evidence.get("quality_sum") or 0.0) / max(
            int(s0_evidence.get("uses") or 1), 1
        )
        if s0_quality < 0.3:
            return StrategyExplorationDecision(
                authorized=True,
                reason="INSUFFICIENT_PRIMARY_EVIDENCE",
                candidate_strategy=candidate,
                context={
                    "context": context,
                    "strategy_s0": strategy_s0,
                    "s0_quality": s0_quality,
                },
                trigger_metrics=trigger_metrics,
            )

        if novelty > 0.8:
            return StrategyExplorationDecision(
                authorized=True,
                reason="HIGH_NOVELTY",
                candidate_strategy=candidate,
                context={"context": context, "strategy_s0": strategy_s0},
                trigger_metrics=trigger_metrics,
            )

        return StrategyExplorationDecision(
            authorized=False,
            reason="NO_SAFE_TRIGGER",
            candidate_strategy=candidate,
            context={"context": context, "strategy_s0": strategy_s0},
            trigger_metrics=trigger_metrics,
        )

    def _uncertainty_bar(self) -> float:
        """Exploration uncertainty threshold (S7): a well-calibrated system
        (live ECE <= 0.10 over >= 20 pairs) is trusted more, so it explores
        LESS by raising the bar from 0.70 to 0.85. Nothing is changed while
        calibration evidence is thin (n < 20)."""
        cal = self._calibration
        if cal is None:
            return 0.70
        try:
            if not hasattr(cal, "effective_uncertainty_threshold"):
                return 0.70
            return float(cal.effective_uncertainty_threshold() or 0.70)
        except Exception:
            return 0.70

    def to_dict(self) -> Dict[str, Any]:
        return {
            "last_exploration": dict(self._last_exploration),
            "last_global_exploration": self._last_global_exploration,
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._last_exploration = dict(data.get("last_exploration") or {})
        self._last_global_exploration = float(
            data.get("last_global_exploration") or 0.0)
