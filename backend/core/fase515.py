"""FASE 5.15 — Memory Promotion Authority Migration audit.

Additive, flag-protected migration of the memory promotion paths that
historically promoted knowledge into consolidated / verified memory without an
authority check:

  * ``CognitiveMemoryController`` — the ``consolidate`` status promotion
    (UNCERTAIN → VALIDATED) and the ``store`` confidence promotion
    (verified = confidence > 0.7 → consolidated);
  * ``EvolutionaryMemory`` — the confidence-threshold promotion
    (``store_experience_raw``), the automatic consolidation
    (``store_experience``), the explicit promotion
    (``promote_to_consolidated``) and the verified-flag promotion
    (``ConsolidatedMemory.consolidate`` / ``advanced_consolidation``).

The migration is flag-protected and additive:

    KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED = false (default)
        → the promotion paths reproduce the legacy behaviour byte-for-byte
          (the legacy threshold / verified-flag / automatic rules still apply
          exactly as at HEAD)

    KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED = true
        → a promotion to consolidated / verified memory is executed only when
          the full verified chain is present:
            candidate id → ValidationPipeline VALIDATED → KAE consolidation →
            KG verified → KnowledgeState updated
        → without the chain the promotion is blocked (allowed=False +
          block_reason): never promoted, never lost, never deleted.

This module is read-only with respect to production state: it only documents
and audits the promotion methods. It never stores document / memory text (only
an object hash) and its audit log is append-only.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")

FASE_VERSION = "5.15"
PIPELINE_VERSION = FASE_VERSION

# ── Classifications ─────────────────────────────────────────────────────────
CLASS_AUTHENTICATED = "AUTHENTICATED"
CLASS_LEGACY_ALLOWED = "LEGACY_ALLOWED"
CLASS_UNSAFE_PROMOTION = "UNSAFE_PROMOTION"
CLASS_UNKNOWN = "UNKNOWN"
ALL_CLASSIFICATIONS = (
    CLASS_AUTHENTICATED,
    CLASS_LEGACY_ALLOWED,
    CLASS_UNSAFE_PROMOTION,
    CLASS_UNKNOWN,
)

# ── Promotion-type taxonomy (mirrors FASE 5.10 write types) ─────────────────
PT_STATUS = "status_promotion"
PT_CONFIDENCE = "confidence_promotion"
PT_CONFIDENCE_THRESHOLD = "confidence_threshold"
PT_AUTOMATIC = "automatic_consolidation"
PT_EXPLICIT = "explicit_promotion"
PT_VERIFIED = "verified_flag"
ALL_PROMOTION_TYPES = (
    PT_STATUS,
    PT_CONFIDENCE,
    PT_CONFIDENCE_THRESHOLD,
    PT_AUTOMATIC,
    PT_EXPLICIT,
    PT_VERIFIED,
)

# ── Safety gate modes ────────────────────────────────────────────────────────
MODE_LEGACY = "LEGACY"
MODE_SHADOW = "SHADOW"
MODE_PILOT = "PILOT"
MODE_BLOCK = "BLOCK"
ALL_GATE_MODES = (MODE_LEGACY, MODE_SHADOW, MODE_PILOT, MODE_BLOCK)
EXPLICIT_GATE_MODES = (MODE_SHADOW, MODE_PILOT)  # may only be requested explicitly

_REPO = None


def _repo_root() -> "Any":
    """Repo root (two parents above backend/core)."""
    import pathlib
    global _REPO
    if _REPO is None:
        _REPO = pathlib.Path(__file__).resolve().parents[2]
    return _REPO


def _read_source(rel: str) -> str:
    """Read a repo source file (read-only). Returns "" on failure."""
    try:
        return (_repo_root() / rel).read_text(encoding="utf-8")
    except Exception as exc:  # pragma: no cover - defensive
        log.debug("fase515: cannot read %s: %s", rel, exc, exc_info=True)
        return ""


def _content_hash(content: Any) -> str:
    """Deterministic short hash of a document / memory object. Never stores raw
    document or memory text."""
    raw = content if isinstance(content, str) else str(getattr(content, "content", "") or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ═════════════════════════════════════════════════════════════════════════════
# 5.15.A — Memory promotion authority report (read-only audit)
# ═════════════════════════════════════════════════════════════════════════════

# Documented memory promotion paths outside the authority chain. `direct_markers`
# are literal fragments that prove the legacy promotion exists; `router_markers`
# prove the path now routes through the memory promotion authority router. The
# boolean fields document which chain elements the promotion method can carry
# (via the injected evidence or the KnowledgeItem chain fields).
_PROMOTION_PATHS: List[Dict[str, Any]] = [
    {
        "source_component": "cognitive_memory_controller",
        "method": "consolidate",
        "file": "backend/core/cognitive_memory_controller.py",
        "promotion_type": PT_STATUS,
        "source_level": "uncertain",
        "target_level": "validated",
        "direct_markers": ["entry.status = KnowledgeStatus.VALIDATED"],
        "router_markers": ["_memory_promotion_router", "promotion_allowed"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    },
    {
        "source_component": "cognitive_memory_controller",
        "method": "store",
        "file": "backend/core/cognitive_memory_controller.py",
        "promotion_type": PT_CONFIDENCE,
        "source_level": "unverified",
        "target_level": "verified",
        "direct_markers": ["verified=confidence > 0.7"],
        "router_markers": ["_memory_promotion_router"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    },
    {
        "source_component": "evolutionary_memory",
        "method": "store_experience_raw",
        "file": "backend/core/evolutionary_memory.py",
        "promotion_type": PT_CONFIDENCE_THRESHOLD,
        "source_level": "ephemeral",
        "target_level": "consolidated",
        "direct_markers": ["if item.verified or item.confidence >= 0.7:"],
        "router_markers": ["_promotion_router"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    },
    {
        "source_component": "evolutionary_memory",
        "method": "store_experience",
        "file": "backend/core/evolutionary_memory.py",
        "promotion_type": PT_AUTOMATIC,
        "source_level": "ephemeral",
        "target_level": "consolidated",
        "direct_markers": ["if error < 0.3:"],
        "router_markers": ["_promotion_router"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    },
    {
        "source_component": "evolutionary_memory",
        "method": "promote_to_consolidated",
        "file": "backend/core/evolutionary_memory.py",
        "promotion_type": PT_EXPLICIT,
        "source_level": "ephemeral",
        "target_level": "consolidated",
        "direct_markers": ["self.ephemeral.items.remove(item)"],
        "router_markers": ["_promotion_router"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    },
    {
        "source_component": "evolutionary_memory",
        "method": "consolidate",
        "file": "backend/core/evolutionary_memory.py",
        "promotion_type": PT_VERIFIED,
        "source_level": "unverified",
        "target_level": "verified",
        "direct_markers": ["item.verified = True"],
        "router_markers": ["_promotion_router"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    },
]


@dataclass
class MemoryPromotionAuthorityReport:
    """Audit record for one memory promotion method outside the authority chain.

    ``classification`` is one of AUTHENTICATED / LEGACY_ALLOWED /
    UNSAFE_PROMOTION / UNKNOWN. Never contains document or memory content.
    """

    component: str
    method: str
    promotion_type: str
    source_level: str
    target_level: str
    has_candidate_id: bool = False
    has_validation: bool = False
    has_KAE_context: bool = False  # noqa: N815
    has_KG_verified: bool = False  # noqa: N815
    has_KnowledgeState_confirmation: bool = False  # noqa: N815
    classification: str = CLASS_UNKNOWN

    def to_dict(self) -> Dict[str, Any]:
        return {
            "component": self.component,
            "method": self.method,
            "promotion_type": self.promotion_type,
            "source_level": self.source_level,
            "target_level": self.target_level,
            "has_candidate_id": self.has_candidate_id,
            "has_validation": self.has_validation,
            "has_KAE_context": self.has_KAE_context,
            "has_KG_verified": self.has_KG_verified,
            "has_KnowledgeState_confirmation": self.has_KnowledgeState_confirmation,
            "classification": self.classification,
        }


def _classify_path(source: str, path: Dict[str, Any]) -> str:
    """Classify a promotion path from its source text (read-only)."""
    routed = any(m in source for m in path["router_markers"])
    direct = any(m in source for m in path["direct_markers"])
    if routed:
        return CLASS_AUTHENTICATED
    if direct:
        return CLASS_UNSAFE_PROMOTION
    return CLASS_UNKNOWN


def build_memory_promotion_authority_report() -> List[MemoryPromotionAuthorityReport]:
    """5.15.A — Audit every documented memory promotion method outside the
    authority chain.

    Pure analysis: reads the target source files and verifies the documented
    markers. Never modifies the code, the memory or the KG.
    """
    reports: List[MemoryPromotionAuthorityReport] = []
    for path in _PROMOTION_PATHS:
        src = _read_source(path["file"])
        reports.append(MemoryPromotionAuthorityReport(
            component=path["source_component"],
            method=path["method"],
            promotion_type=path["promotion_type"],
            source_level=path["source_level"],
            target_level=path["target_level"],
            has_candidate_id=path["has_candidate_id"],
            has_validation=path["has_validation"],
            has_KAE_context=path["has_KAE_context"],
            has_KG_verified=path["has_KG_verified"],
            has_KnowledgeState_confirmation=path["has_KnowledgeState_confirmation"],
            classification=_classify_path(src, path),
        ))
    return reports


def classify_promotion_attempt(
    *,
    enabled: bool = False,
    allowed: bool = False,
    block_reason: str = "",
) -> str:
    """Classify a runtime promotion attempt for the audit log.

    LEGACY_ALLOWED when the flag is OFF (the legacy promotion semantics are in
    effect); AUTHENTICATED when the flag is ON and the gate allowed the
    promotion; UNSAFE_PROMOTION when the flag is ON and the gate refused it;
    UNKNOWN otherwise.
    """
    if not enabled:
        return CLASS_LEGACY_ALLOWED
    if not allowed:
        return CLASS_UNSAFE_PROMOTION
    return CLASS_AUTHENTICATED


def unsafe_promotion_open(report: Optional[List[MemoryPromotionAuthorityReport]] = None) -> bool:
    """True when any documented promotion path is still unguarded."""
    report = report if report is not None else build_memory_promotion_authority_report()
    return any(r.classification == CLASS_UNSAFE_PROMOTION for r in report)


# ═════════════════════════════════════════════════════════════════════════════
# 5.15.B — Memory authority safety gate
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class MemoryAuthoritySafetyGate:
    """Safety gate for the memory promotion authority migration. Default mode is
    LEGACY.

    Rules:
      * flag OFF → LEGACY (default path, byte-identical behaviour);
      * flag ON and safe → PILOT (controlled activation);
      * flag ON and any unsafe signal (unsafe promotions, missing chain
        elements, rollback not proven) → BLOCK;
      * SHADOW/PILOT may be requested explicitly (never BLOCK, never LEGACY).
    """

    mode: str = MODE_LEGACY
    blocking_reasons: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    evaluations: List[Dict[str, Any]] = field(default_factory=list)

    def evaluate(
        self,
        *,
        unsafe_promotion_count: int = 0,
        missing_candidate_count: int = 0,
        missing_validation_count: int = 0,
        missing_provenance_count: int = 0,
        missing_KG_verification_count: int = 0,  # noqa: N803
        missing_KnowledgeState_update_count: int = 0,  # noqa: N803
        rollback_test_passed: bool = False,
        flag_enabled: bool = False,
    ) -> str:
        """Evaluate readiness. Returns the resolved mode and records it."""
        reasons: List[str] = []
        if unsafe_promotion_count > 0:
            reasons.append("unsafe_promotions_present")
        if missing_candidate_count > 0:
            reasons.append("missing_candidate")
        if missing_validation_count > 0:
            reasons.append("missing_validation")
        if missing_provenance_count > 0:
            reasons.append("missing_provenance")
        if missing_KG_verification_count > 0:
            reasons.append("missing_KG_verification")
        if missing_KnowledgeState_update_count > 0:
            reasons.append("missing_KnowledgeState_update")
        if not rollback_test_passed:
            reasons.append("rollback_test_not_passed")

        if flag_enabled and reasons:
            mode = MODE_BLOCK
        elif flag_enabled:
            mode = MODE_PILOT
        else:
            mode = MODE_LEGACY

        self.mode = mode
        self.blocking_reasons = reasons
        self.evidence = {
            "unsafe_promotion_count": unsafe_promotion_count,
            "missing_candidate_count": missing_candidate_count,
            "missing_validation_count": missing_validation_count,
            "missing_provenance_count": missing_provenance_count,
            "missing_KG_verification_count": missing_KG_verification_count,
            "missing_KnowledgeState_update_count": missing_KnowledgeState_update_count,
            "rollback_test_passed": rollback_test_passed,
            "flag_enabled": flag_enabled,
        }
        self.evaluations.append({
            "mode": mode,
            "blocking_reasons": list(reasons),
            "timestamp": time.time(),
        })
        return mode

    def request(self, mode: str) -> str:
        """Explicit activation request (SHADOW / PILOT only). Any request for
        BLOCK is refused — it is always derived. Default stays LEGACY."""
        if mode in EXPLICIT_GATE_MODES:
            self.mode = mode
            return self.mode
        return MODE_LEGACY

    def readiness(self) -> Dict[str, Any]:
        """Current status snapshot. Read-only."""
        return {
            "mode": self.mode,
            "blocking_reasons": list(self.blocking_reasons),
            "flag_enabled": self.evidence.get("flag_enabled", False),
            "activation_ready": self.mode in (MODE_PILOT, MODE_SHADOW),
            "pipeline_version": PIPELINE_VERSION,
        }


def evaluate_memory_authority_gate_from_report(
    report: Optional[List[MemoryPromotionAuthorityReport]] = None,
    *,
    flag_enabled: bool = False,
    rollback_test_passed: bool = False,
) -> Tuple[str, List[str]]:
    """Evaluate the safety gate using the live audit report (read-only)."""
    report = report if report is not None else build_memory_promotion_authority_report()
    unsafe = [r for r in report if r.classification == CLASS_UNSAFE_PROMOTION]
    gate = MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        unsafe_promotion_count=len(unsafe),
        missing_candidate_count=len([r for r in report if not r.has_candidate_id]),
        missing_validation_count=len([r for r in report if not r.has_validation]),
        missing_provenance_count=0,
        missing_KG_verification_count=len([r for r in report if not r.has_KG_verified]),
        missing_KnowledgeState_update_count=len(
            [r for r in report if not r.has_KnowledgeState_confirmation]),
        rollback_test_passed=rollback_test_passed,
        flag_enabled=flag_enabled,
    )
    return mode, list(gate.blocking_reasons)


# ═════════════════════════════════════════════════════════════════════════════
# 5.15.C — Memory authority metrics
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class MemoryAuthorityMetrics:
    """Counters for every promotion attempt routed through the memory authority."""

    promotion_attempts: int = 0
    allowed_promotions: int = 0
    blocked_promotions: int = 0
    legacy_promotions_detected: int = 0
    missing_candidate: int = 0
    missing_validation: int = 0
    missing_provenance: int = 0
    missing_KG_verification: int = 0  # noqa: N815
    missing_KnowledgeState_update: int = 0  # noqa: N815
    unsafe_promotion_count: int = 0

    def record_attempt(
        self,
        *,
        allowed: bool = False,
        legacy: bool = False,
        block_reason: str = "",
    ) -> None:
        self.promotion_attempts += 1
        if legacy:
            self.legacy_promotions_detected += 1
            return
        if allowed:
            self.allowed_promotions += 1
            return
        self.blocked_promotions += 1
        self.unsafe_promotion_count += 1
        if "missing_candidate" in block_reason:
            self.missing_candidate += 1
        if "missing_validation" in block_reason:
            self.missing_validation += 1
        if "missing_provenance" in block_reason:
            self.missing_provenance += 1
        if "missing_KG_verification" in block_reason:
            self.missing_KG_verification += 1
        if "missing_KnowledgeState_update" in block_reason:
            self.missing_KnowledgeState_update += 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "promotion_attempts": self.promotion_attempts,
            "allowed_promotions": self.allowed_promotions,
            "blocked_promotions": self.blocked_promotions,
            "legacy_promotions_detected": self.legacy_promotions_detected,
            "missing_candidate": self.missing_candidate,
            "missing_validation": self.missing_validation,
            "missing_provenance": self.missing_provenance,
            "missing_KG_verification": self.missing_KG_verification,
            "missing_KnowledgeState_update": self.missing_KnowledgeState_update,
            "unsafe_promotion_count": self.unsafe_promotion_count,
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.15.D — Append-only audit log
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class MemoryAuthorityAuditEvent:
    """Audit event. NEVER stores document / memory text — only an object hash."""

    timestamp: float
    component: str
    operation: str
    decision: str
    reason: str = ""
    hash: str = ""
    mode: str = MODE_LEGACY
    classification: str = CLASS_UNKNOWN

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "component": self.component,
            "operation": self.operation,
            "decision": self.decision,
            "reason": self.reason,
            "hash": self.hash,
            "mode": self.mode,
            "classification": self.classification,
        }


class MemoryAuthorityAuditLog:
    """Append-only audit log. Events are never edited, removed or re-ordered."""

    def __init__(self) -> None:
        self._events: List[MemoryAuthorityAuditEvent] = []

    def append(self, event: MemoryAuthorityAuditEvent) -> None:
        self._events.append(event)

    def record(
        self,
        *,
        component: str,
        operation: str,
        decision: str,
        reason: str = "",
        document: Any = None,
        mode: str = MODE_LEGACY,
        classification: str = CLASS_UNKNOWN,
    ) -> MemoryAuthorityAuditEvent:
        event = MemoryAuthorityAuditEvent(
            timestamp=time.time(),
            component=component,
            operation=operation,
            decision=decision,
            reason=reason,
            hash=_content_hash(document) if document is not None else "",
            mode=mode,
            classification=classification,
        )
        self._events.append(event)
        return event

    def events(self) -> List[MemoryAuthorityAuditEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)

    def as_dicts(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._events]
