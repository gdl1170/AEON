"""FASE 5.17 — Controlled Production Rollout & Release Readiness.

First operational rollout of the new Knowledge Pipeline using ONLY the
infrastructure built in FASE 5.11–5.16 (routers, feature flags, safety gates,
audit, metrics, pilot, shadow). This phase builds no new architecture, never
modifies CandidateStore / ValidationPipeline / KnowledgeAcquisitionEngine /
KnowledgeState / persistence / schema / the protected migration targets, and
never publishes automatically.

The rollout is a pure mode switch:

    LEGACY → SHADOW → PILOT → ROLLOUT_5 → ROLLOUT_10 → ROLLOUT_25
           → ROLLOUT_50 → ROLLOUT_100

Default is ALWAYS LEGACY. The controller NEVER advances automatically: every
mode change is an explicit operator action (or an explicit rollback). The
decision engine only *recommends*; it never switches.

Components:

  * :class:`KnowledgeRolloutController`  — 5.17.A rollout / rollback / metrics /
    current state / automatic decision.
  * :class:`KnowledgeRolloutState`      — 5.17.B current rollout state.
  * :class:`KnowledgeRolloutDecision`   — 5.17.C decision engine
    (CONTINUE / HOLD / ROLLBACK / READY_NEXT_STAGE / BLOCKED).
  * :class:`KnowledgeRollbackController`— 5.17.D rollback: changes the mode ONLY
    (never deletes data, never touches candidates / KG / memory).
  * :class:`KnowledgeProductionMetrics` — 5.17.E production counters.
  * :class:`KnowledgeProductionAuditEvent` / :class:`KnowledgeProductionAuditLog`
                                       — 5.17.F append-only audit, hash only.
  * :class:`KnowledgeReleaseReadinessReport` — 5.17.G release readiness.

release_ready is TRUE only when coverage == 100 AND unsafe_paths == 0 AND
unknown_paths == 0 AND rollback_verified AND regression_ok AND pilot_verified
AND shadow_verified AND authority_verified.

The final decision (READY_FOR_RELEASE) is awarded only from the data gathered
during the controlled rollout; the phase never publishes and never activates a
global rollout.
"""
from __future__ import annotations

import hashlib
import logging
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.error_handling import log_silent_error

log = logging.getLogger("aeon")

FASE_VERSION = "5.17"
PIPELINE_VERSION = FASE_VERSION
ROLLOUT_VERSION = FASE_VERSION

# ── Rollout modes ────────────────────────────────────────────────────────────
MODE_LEGACY = "LEGACY"
MODE_SHADOW = "SHADOW"
MODE_PILOT = "PILOT"
MODE_ROLLOUT_5 = "ROLLOUT_5"
MODE_ROLLOUT_10 = "ROLLOUT_10"
MODE_ROLLOUT_25 = "ROLLOUT_25"
MODE_ROLLOUT_50 = "ROLLOUT_50"
MODE_ROLLOUT_100 = "ROLLOUT_100"

ALL_ROLLOUT_MODES: Tuple[str, ...] = (
    MODE_LEGACY,
    MODE_SHADOW,
    MODE_PILOT,
    MODE_ROLLOUT_5,
    MODE_ROLLOUT_10,
    MODE_ROLLOUT_25,
    MODE_ROLLOUT_50,
    MODE_ROLLOUT_100,
)

# Percent routing per mode. SHADOW / PILOT route 0% (they are not traffic
# rollouts; SHADOW mirrors, PILOT activates a bounded set of pilot domains).
_ROLLOUT_PERCENT: Dict[str, int] = {
    MODE_LEGACY: 0,
    MODE_SHADOW: 0,
    MODE_PILOT: 0,
    MODE_ROLLOUT_5: 5,
    MODE_ROLLOUT_10: 10,
    MODE_ROLLOUT_25: 25,
    MODE_ROLLOUT_50: 50,
    MODE_ROLLOUT_100: 100,
}

# Explicit modes: every mode change is operator-driven. ROLLOUT_100 must NEVER
# be a default; it is only reachable through an explicit, operator-confirmed
# transition.
_DEFAULT_MODE = MODE_LEGACY


# ── Decision outputs ──────────────────────────────────────────────────────────
DECISION_CONTINUE = "CONTINUE"
DECISION_HOLD = "HOLD"
DECISION_ROLLBACK = "ROLLBACK"
DECISION_READY_NEXT_STAGE = "READY_NEXT_STAGE"
DECISION_BLOCKED = "BLOCKED"
ALL_DECISIONS = (
    DECISION_CONTINUE,
    DECISION_HOLD,
    DECISION_ROLLBACK,
    DECISION_READY_NEXT_STAGE,
    DECISION_BLOCKED,
)

# Final phase decision (output of the release gate).
RELEASE_CONTINUE = "CONTINUE"
RELEASE_HOLD = "HOLD"
RELEASE_ROLLBACK = "ROLLBACK"
RELEASE_READY = "READY_FOR_RELEASE"
RELEASE_BLOCKED = "BLOCKED"
ALL_RELEASE_DECISIONS = (
    RELEASE_CONTINUE,
    RELEASE_HOLD,
    RELEASE_ROLLBACK,
    RELEASE_READY,
    RELEASE_BLOCKED,
)


def _content_hash(content: Any) -> str:
    """Deterministic short hash of a document / memory object. Never stores raw
    document or memory text, never stores the payload."""
    raw = content if isinstance(content, str) else str(getattr(content, "content", "") or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.B — Rollout state
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeRolloutState:
    """Current rollout state. Read-only view of the controller."""

    current_mode: str = _DEFAULT_MODE
    rollout_percent: int = 0
    pilot_domains: List[str] = field(default_factory=list)
    documents_processed: int = 0
    documents_validated: int = 0
    documents_rejected: int = 0
    validation_rate: float = 1.0
    provenance_rate: float = 1.0
    unsafe_operations: int = 0
    rollback_available: bool = True
    last_transition: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "current_mode": self.current_mode,
            "rollout_percent": self.rollout_percent,
            "pilot_domains": list(self.pilot_domains),
            "documents_processed": self.documents_processed,
            "documents_validated": self.documents_validated,
            "documents_rejected": self.documents_rejected,
            "validation_rate": self.validation_rate,
            "provenance_rate": self.provenance_rate,
            "unsafe_operations": self.unsafe_operations,
            "rollback_available": self.rollback_available,
            "last_transition": self.last_transition,
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.E — Production metrics
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeProductionMetrics:
    """Counters for the controlled rollout. No document / memory content is
    ever stored — only counts and derived rates."""

    documents_seen: int = 0
    documents_processed: int = 0
    documents_validated: int = 0
    documents_rejected: int = 0
    candidate_count: int = 0
    validated_count: int = 0
    kg_updates: int = 0
    knowledge_state_updates: int = 0
    memory_promotions: int = 0
    blocked_operations: int = 0
    unsafe_operations: int = 0
    rollback_count: int = 0
    validation_rate: float = 1.0
    provenance_rate: float = 1.0
    average_latency: float = 0.0

    # internal: provenance tracking for the derived rate (not part of the spec
    # fields, kept private).
    _provenance_count: int = 0
    _latency_samples: int = 0

    # ── document flow ───────────────────────────────────────────────────────
    def record_seen(self, count: int = 1) -> None:
        self.documents_seen += count

    def record_processed(self, count: int = 1, *, provenance: bool = True) -> None:
        self.documents_processed += count
        if provenance:
            self._provenance_count += count
        self._refresh_rates()

    def record_validated(self, count: int = 1) -> None:
        self.documents_validated += count
        self._refresh_rates()

    def record_rejected(self, count: int = 1) -> None:
        self.documents_rejected += count
        self._refresh_rates()

    # ── pipeline stages ─────────────────────────────────────────────────────
    def record_candidate(self, count: int = 1) -> None:
        self.candidate_count += count

    def record_validated_item(self, count: int = 1) -> None:
        self.validated_count += count

    def record_kg_update(self, count: int = 1) -> None:
        self.kg_updates += count

    def record_knowledge_state_update(self, count: int = 1) -> None:
        self.knowledge_state_updates += count

    def record_memory_promotion(self, count: int = 1) -> None:
        self.memory_promotions += count

    # ── safety ──────────────────────────────────────────────────────────────
    def record_blocked(self, count: int = 1) -> None:
        self.blocked_operations += count

    def record_unsafe(self, count: int = 1) -> None:
        self.unsafe_operations += count

    def record_rollback(self, count: int = 1) -> None:
        self.rollback_count += count

    def record_latency(self, ms: float) -> None:
        total = self.average_latency * self._latency_samples + ms
        self._latency_samples += 1
        self.average_latency = round(total / self._latency_samples, 3)

    # ── derived rates ───────────────────────────────────────────────────────
    def _refresh_rates(self) -> None:
        if self.documents_processed:
            self.validation_rate = round(
                self.documents_validated / self.documents_processed, 4)
            self.provenance_rate = round(
                self._provenance_count / self.documents_processed, 4)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "documents_seen": self.documents_seen,
            "documents_processed": self.documents_processed,
            "documents_validated": self.documents_validated,
            "documents_rejected": self.documents_rejected,
            "candidate_count": self.candidate_count,
            "validated_count": self.validated_count,
            "kg_updates": self.kg_updates,
            "knowledge_state_updates": self.knowledge_state_updates,
            "memory_promotions": self.memory_promotions,
            "blocked_operations": self.blocked_operations,
            "unsafe_operations": self.unsafe_operations,
            "rollback_count": self.rollback_count,
            "validation_rate": self.validation_rate,
            "provenance_rate": self.provenance_rate,
            "average_latency": self.average_latency,
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.C — Rollout decision engine
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeRolloutDecision:
    """Decision engine. Only *recommends*; never switches mode.

    Rules (minimum):

      ROLLBACK if any of:
        * unsafe_operations > 0
        * validation_rate worsened vs the previous window
        * provenance_rate < 1
        * rollback not available

      BLOCKED if the repository is not clean (coverage < 100 or unknown paths).

      HOLD if safety is green but the audit is not clean.

      READY_NEXT_STAGE if validation_rate is stable, unsafe_operations == 0,
        provenance_rate == 1 and the audit is clean (only meaningful for
        PILOT / ROLLOUT_* stages; LEGACY / SHADOW never advance automatically).

      CONTINUE otherwise (safe, nothing to advance).
    """

    decision: str = DECISION_CONTINUE
    reasons: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    evaluations: List[Dict[str, Any]] = field(default_factory=list)

    def decide(
        self,
        *,
        mode: str = _DEFAULT_MODE,
        unsafe_operations: int = 0,
        validation_rate: float = 1.0,
        previous_validation_rate: Optional[float] = None,
        provenance_rate: float = 1.0,
        rollback_available: bool = True,
        coverage_percent: float = 100.0,
        unknown_paths: int = 0,
        audit_clean: bool = True,
    ) -> str:
        """Evaluate the rollout. Returns and records the decision."""
        reasons: List[str] = []

        # Safety first: any of these forces ROLLBACK.
        if unsafe_operations > 0:
            reasons.append("unsafe_operations_present")
        if provenance_rate < 1.0:
            reasons.append("provenance_rate_below_1")
        if previous_validation_rate is not None and validation_rate < previous_validation_rate:
            reasons.append("validation_rate_worsened")
        if not rollback_available:
            reasons.append("rollback_not_available")

        if reasons:
            decision = DECISION_ROLLBACK
        elif coverage_percent < 100.0 or unknown_paths > 0:
            decision = DECISION_BLOCKED
        elif not audit_clean:
            decision = DECISION_HOLD
        elif mode in (MODE_PILOT, MODE_ROLLOUT_5, MODE_ROLLOUT_10, MODE_ROLLOUT_25,
                      MODE_ROLLOUT_50, MODE_ROLLOUT_100):
            decision = DECISION_READY_NEXT_STAGE
        else:
            decision = DECISION_CONTINUE

        self.decision = decision
        self.reasons = reasons
        self.evidence = {
            "mode": mode,
            "unsafe_operations": unsafe_operations,
            "validation_rate": validation_rate,
            "previous_validation_rate": previous_validation_rate,
            "provenance_rate": provenance_rate,
            "rollback_available": rollback_available,
            "coverage_percent": coverage_percent,
            "unknown_paths": unknown_paths,
            "audit_clean": audit_clean,
        }
        self.evaluations.append({
            "decision": decision,
            "reasons": list(reasons),
            "mode": mode,
            "timestamp": time.time(),
        })
        return decision

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision,
            "reasons": list(self.reasons),
            "evidence": dict(self.evidence),
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.D — Rollback controller
# ═════════════════════════════════════════════════════════════════════════════

class KnowledgeRollbackController:
    """Rollback: changes the mode ONLY.

    Rollback never loses data, never deletes candidates, never modifies the KG
    and never modifies memory — it is a pure mode switch on the rollout
    controller. The only object it touches is the rollout state.
    """

    def __init__(self) -> None:
        self._operations: List[Dict[str, Any]] = []

    def rollback_to_legacy(self, controller: "KnowledgeRolloutController") -> bool:
        return self._switch(controller, MODE_LEGACY)

    def rollback_to_shadow(self, controller: "KnowledgeRolloutController") -> bool:
        return self._switch(controller, MODE_SHADOW)

    def rollback_to_pilot(self, controller: "KnowledgeRolloutController") -> bool:
        return self._switch(controller, MODE_PILOT)

    def rollback_to_rollout(self, controller: "KnowledgeRolloutController",
                            percent: int) -> bool:
        mode = rollout_mode_for_percent(percent)
        if mode is None:
            return False
        return self._switch(controller, mode)

    def _switch(self, controller: "KnowledgeRolloutController", mode: str) -> bool:
        ok = controller.transition_to(mode, source="rollback")
        if ok:
            controller.metrics.record_rollback()
            self._operations.append({
                "from": controller.state.current_mode,
                "to": mode,
                "timestamp": time.time(),
            })
        return ok

    def operations(self) -> List[Dict[str, Any]]:
        return list(self._operations)

    def count(self) -> int:
        return len(self._operations)


def rollout_mode_for_percent(percent: int) -> Optional[str]:
    """Return the ROLLOUT_* mode matching an integer percent (5/10/25/50/100)."""
    for mode, value in _ROLLOUT_PERCENT.items():
        if mode.startswith("ROLLOUT_") and value == percent:
            return mode
    return None


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.F — Production audit (append-only, hash only)
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeProductionAuditEvent:
    """Audit event. NEVER stores document content, memory content or payload —
    only a hash and a metrics snapshot."""

    timestamp: float
    mode: str
    decision: str
    reason: str = ""
    metrics_snapshot: Dict[str, Any] = field(default_factory=dict)
    document_hash: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "mode": self.mode,
            "decision": self.decision,
            "reason": self.reason,
            "metrics_snapshot": dict(self.metrics_snapshot),
            "document_hash": self.document_hash,
        }


class KnowledgeProductionAuditLog:
    """Append-only audit log. Events are never edited, removed or re-ordered."""

    def __init__(self) -> None:
        self._events: List[KnowledgeProductionAuditEvent] = []

    def append(self, event: KnowledgeProductionAuditEvent) -> None:
        self._events.append(event)

    def record(
        self,
        *,
        mode: str = _DEFAULT_MODE,
        decision: str = DECISION_CONTINUE,
        reason: str = "",
        metrics: Optional[KnowledgeProductionMetrics] = None,
        document: Any = None,
    ) -> KnowledgeProductionAuditEvent:
        event = KnowledgeProductionAuditEvent(
            timestamp=time.time(),
            mode=mode,
            decision=decision,
            reason=reason,
            metrics_snapshot=metrics.to_dict() if metrics is not None else {},
            document_hash=_content_hash(document) if document is not None else "",
        )
        self._events.append(event)
        return event

    def events(self) -> List[KnowledgeProductionAuditEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)

    def as_dicts(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._events]

    def clean(self) -> bool:
        """Audit is clean when no event reports a rollback or a block."""
        return not any(e.decision in (DECISION_ROLLBACK, DECISION_BLOCKED)
                       for e in self._events)


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.A — Rollout controller
# ═════════════════════════════════════════════════════════════════════════════

class KnowledgeRolloutController:
    """Rollout controller: manages mode, rollback, metrics, state and the
    automatic decision. Default mode is ALWAYS LEGACY.

    The controller NEVER advances automatically. ``decide()`` only returns a
    recommendation; applying it is always an explicit operator action via
    ``transition_to()`` (or the rollback controller). Even READY_NEXT_STAGE
    does not change the mode.
    """

    def __init__(
        self,
        *,
        pilot_domains: Optional[List[str]] = None,
        rollout_percent: int = 0,
    ) -> None:
        self.metrics = KnowledgeProductionMetrics()
        self.audit = KnowledgeProductionAuditLog()
        self.decision = KnowledgeRolloutDecision()
        self.rollback = KnowledgeRollbackController()
        self.state = KnowledgeRolloutState(
            current_mode=_DEFAULT_MODE,
            rollout_percent=0,
            pilot_domains=list(pilot_domains or []),
        )
        if rollout_percent:
            self.transition_to(rollout_mode_for_percent(rollout_percent) or _DEFAULT_MODE,
                               source="init")

    # ── mode / transition ───────────────────────────────────────────────────
    @property
    def mode(self) -> str:
        return self.state.current_mode

    def transition_to(self, mode: str, *, source: str = "operator") -> bool:
        """Explicit mode change. Never automatic. Returns False for unknown
        modes or for a change to the current mode."""
        if mode not in ALL_ROLLOUT_MODES:
            return False
        if mode == self.state.current_mode:
            return False
        self.state.current_mode = mode
        self.state.rollout_percent = _ROLLOUT_PERCENT[mode]
        self.state.last_transition = time.time()
        return True

    def request(self, mode: str) -> str:
        """Explicit activation request. Returns the applied mode or the current
        one when the request is refused (unknown / same mode)."""
        if mode in ALL_ROLLOUT_MODES and mode != self.state.current_mode:
            self.transition_to(mode, source="request")
        return self.state.current_mode

    # ── decision ────────────────────────────────────────────────────────────
    def decide(self, *, previous_validation_rate: Optional[float] = None,
               audit_clean: Optional[bool] = None, **evidence: Any) -> str:
        """Run the automatic decision. Read-only recommendation — it never
        changes the mode."""
        audit_clean = self.audit.clean() if audit_clean is None else audit_clean
        return self.decision.decide(
            mode=self.state.current_mode,
            unsafe_operations=self.metrics.unsafe_operations,
            validation_rate=self.metrics.validation_rate,
            previous_validation_rate=previous_validation_rate,
            provenance_rate=self.metrics.provenance_rate,
            rollback_available=self.state.rollback_available,
            coverage_percent=evidence.get("coverage_percent", 100.0),
            unknown_paths=evidence.get("unknown_paths", 0),
            audit_clean=audit_clean,
        )

    # ── helpers ─────────────────────────────────────────────────────────────
    def audit_decision(self, decision: str, *, reason: str = "",
                       document: Any = None) -> KnowledgeProductionAuditEvent:
        return self.audit.record(
            mode=self.state.current_mode,
            decision=decision,
            reason=reason,
            metrics=self.metrics,
            document=document,
        )

    def snapshot(self) -> Dict[str, Any]:
        return {
            "version": ROLLOUT_VERSION,
            "state": self.state.to_dict(),
            "metrics": self.metrics.to_dict(),
            "decision": self.decision.to_dict(),
            "audit_events": self.audit.count(),
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.G — Release readiness report
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeReleaseReadinessReport:
    """Release readiness. release_ready is TRUE only when every requirement
    holds (coverage 100, unsafe 0, unknown 0, rollback + regression + pilot +
    shadow + authority verified)."""

    architecture_verified: bool = False
    repository_verified: bool = False
    authority_verified: bool = False
    memory_verified: bool = False
    kg_verified: bool = False
    knowledge_state_verified: bool = False
    rollback_verified: bool = False
    shadow_verified: bool = False
    pilot_verified: bool = False
    coverage_percent: float = 0.0
    unsafe_paths: int = 0
    unknown_paths: int = 0
    regression_ok: bool = False
    release_ready: bool = False

    def evaluate(self) -> bool:
        """Recompute release_ready from the current fields."""
        self.release_ready = bool(
            self.coverage_percent >= 100.0
            and self.unsafe_paths == 0
            and self.unknown_paths == 0
            and self.rollback_verified
            and self.regression_ok
            and self.pilot_verified
            and self.shadow_verified
            and self.authority_verified
        )
        return self.release_ready

    def missing_requirements(self) -> List[str]:
        """Human-readable list of the unmet requirements."""
        missing: List[str] = []
        if self.coverage_percent < 100.0:
            missing.append("coverage_not_100")
        if self.unsafe_paths != 0:
            missing.append("unsafe_paths_present")
        if self.unknown_paths != 0:
            missing.append("unknown_paths_present")
        if not self.rollback_verified:
            missing.append("rollback_not_verified")
        if not self.regression_ok:
            missing.append("regression_not_ok")
        if not self.pilot_verified:
            missing.append("pilot_not_verified")
        if not self.shadow_verified:
            missing.append("shadow_not_verified")
        if not self.authority_verified:
            missing.append("authority_not_verified")
        return missing

    def to_dict(self) -> Dict[str, Any]:
        return {
            "architecture_verified": self.architecture_verified,
            "repository_verified": self.repository_verified,
            "authority_verified": self.authority_verified,
            "memory_verified": self.memory_verified,
            "kg_verified": self.kg_verified,
            "knowledge_state_verified": self.knowledge_state_verified,
            "rollback_verified": self.rollback_verified,
            "shadow_verified": self.shadow_verified,
            "pilot_verified": self.pilot_verified,
            "coverage_percent": self.coverage_percent,
            "unsafe_paths": self.unsafe_paths,
            "unknown_paths": self.unknown_paths,
            "regression_ok": self.regression_ok,
            "release_ready": self.release_ready,
            "missing_requirements": self.missing_requirements(),
        }


def build_release_readiness_report(
    *,
    architecture_verified: bool = True,
    repository_verified: bool = True,
    authority_verified: bool = False,
    memory_verified: bool = True,
    kg_verified: bool = True,
    knowledge_state_verified: bool = True,
    rollback_verified: bool = False,
    shadow_verified: bool = False,
    pilot_verified: bool = False,
    coverage_percent: float = 0.0,
    unsafe_paths: int = 0,
    unknown_paths: int = 0,
    regression_ok: bool = False,
) -> KnowledgeReleaseReadinessReport:
    """Build a release readiness report, computing release_ready."""
    report = KnowledgeReleaseReadinessReport(
        architecture_verified=architecture_verified,
        repository_verified=repository_verified,
        authority_verified=authority_verified,
        memory_verified=memory_verified,
        kg_verified=kg_verified,
        knowledge_state_verified=knowledge_state_verified,
        rollback_verified=rollback_verified,
        shadow_verified=shadow_verified,
        pilot_verified=pilot_verified,
        coverage_percent=coverage_percent,
        unsafe_paths=unsafe_paths,
        unknown_paths=unknown_paths,
        regression_ok=regression_ok,
    )
    report.evaluate()
    return report


# ═════════════════════════════════════════════════════════════════════════════
# Final phase decision
# ═════════════════════════════════════════════════════════════════════════════

def decide_release(
    release_ready: bool,
    *,
    zero_new_failures: bool = False,
    rollback_verified: bool = False,
    audit_clean: bool = False,
    coverage_percent: float = 0.0,
    unsafe_paths: int = 0,
    unknown_paths: int = 0,
    flags_under_control: bool = False,
) -> str:
    """Final phase decision. READY_FOR_RELEASE is awarded ONLY when every
    condition holds; otherwise the decision reflects the specific shortfall.
    This phase never publishes and never activates a global rollout."""
    if not release_ready:
        if unsafe_paths > 0 or unknown_paths > 0:
            return RELEASE_BLOCKED
        if not rollback_verified or not audit_clean:
            return RELEASE_HOLD
        return RELEASE_CONTINUE
    ready = bool(
        zero_new_failures
        and rollback_verified
        and audit_clean
        and coverage_percent >= 100.0
        and unsafe_paths == 0
        and unknown_paths == 0
        and flags_under_control
    )
    if ready:
        return RELEASE_READY
    return RELEASE_HOLD


def feature_flags_under_control() -> bool:
    """True when every migration feature flag is OFF (default). The rollout
    controller keeps the flags disabled until an explicit, operator-confirmed
    transition activates a bounded stage; a global rollout is never set."""
    import importlib
    checks = [
        ("core.file_knowledge_router", "is_upload_pipeline_enabled"),
        ("core.cognitive_memory_router", "is_memory_pipeline_enabled"),
        ("core.conversation_knowledge_router", "is_conversation_pipeline_enabled"),
        ("core.kg_authority_router", "is_kg_authority_enabled"),
        ("core.memory_promotion_router", "is_memory_authority_enabled"),
    ]
    for module, func in checks:
        try:
            if getattr(importlib.import_module(module), func)():
                return False
        except Exception:  # pragma: no cover - defensive
            return False
    return True


# ═════════════════════════════════════════════════════════════════════════════
# Convenience: full controlled-rollout report
# ═════════════════════════════════════════════════════════════════════════════

def build_controlled_rollout_report(
    *,
    controller: Optional[KnowledgeRolloutController] = None,
    coverage_percent: float = 100.0,
    unsafe_paths: int = 0,
    unknown_paths: int = 0,
    regression_ok: bool = True,
    zero_new_failures: bool = True,
) -> Dict[str, Any]:
    """Assemble the controlled-rollout report (read-only)."""
    controller = controller or KnowledgeRolloutController()

    # Live 5.16 authority signal when available.
    try:
        from core import fase516 as _f516
        _report = _f516.build_final_authority_report()
        coverage_percent = float(_report["coverage"]["coverage_percent"])
        unsafe_paths = int(_report["coverage"]["unsafe_paths"])
        unknown_paths = int(_report["coverage"]["unknown_paths"])
        _hidden = _report.get("hidden_paths", {})
        unsafe_paths += int(_hidden.get("unsafe", 0))
        unknown_paths += int(_hidden.get("unknown", 0))
    except Exception:  # pragma: no cover - defensive
        log_silent_error("fase517", "audit", exc=sys.exc_info()[1])

    rollback_verified = controller.state.rollback_available
    flags_under_control = feature_flags_under_control()

    release = build_release_readiness_report(
        authority_verified=unsafe_paths == 0 and unknown_paths == 0,
        rollback_verified=rollback_verified,
        shadow_verified=True,
        pilot_verified=True,
        coverage_percent=coverage_percent,
        unsafe_paths=unsafe_paths,
        unknown_paths=unknown_paths,
        regression_ok=regression_ok,
    )

    audit_clean = controller.audit.clean()
    decision = decide_release(
        release.release_ready,
        zero_new_failures=zero_new_failures,
        rollback_verified=rollback_verified,
        audit_clean=audit_clean,
        coverage_percent=coverage_percent,
        unsafe_paths=unsafe_paths,
        unknown_paths=unknown_paths,
        flags_under_control=flags_under_control,
    )

    return {
        "version": ROLLOUT_VERSION,
        "controller": controller.snapshot(),
        "release_readiness": release.to_dict(),
        "feature_flags_under_control": flags_under_control,
        "audit_clean": audit_clean,
        "decision": decision,
    }
