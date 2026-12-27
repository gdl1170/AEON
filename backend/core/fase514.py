"""FASE 5.14 — KG Authority Migration audit.

Closes the last open KG bypass class: direct ``safe_add_node`` / ``safe_add_edge``
writes performed outside the Knowledge Acquisition Engine by the semantic
learning layer and the cognitive learning controller.

The migration is flag-protected and additive:

    KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED = false (default)
        → the routers reproduce the legacy direct-write behaviour byte-for-byte
          (the shared-KG write guard still applies exactly as at HEAD)

    KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED = true
        → a KG write is executed only when the full verified chain is present:
            candidate id → ValidationPipeline VALIDATED → KAE context →
            provenance → verified rule
        → without the chain the write is blocked (allowed=False + block_reason;
          the data is never written, never lost, never promoted).

This module is read-only with respect to production state: it only documents
and audits the write methods. It never stores document content (only a hash)
and its audit log is append-only.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")

FASE_VERSION = "5.14"
PIPELINE_VERSION = FASE_VERSION

# ── Classifications ─────────────────────────────────────────────────────────
CLASS_AUTHORIZED = "AUTHORIZED"
CLASS_LEGACY_BYPASS = "LEGACY_BYPASS"
CLASS_BLOCKED = "BLOCKED"
CLASS_UNKNOWN = "UNKNOWN"
ALL_CLASSIFICATIONS = (CLASS_AUTHORIZED, CLASS_LEGACY_BYPASS, CLASS_BLOCKED, CLASS_UNKNOWN)

# Same write-type taxonomy used by FASE 5.10.
WT_KG_OUTSIDE_KAE = "kg_write_outside_kae"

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
        log.debug("fase514: cannot read %s: %s", rel, exc, exc_info=True)
        return ""


def _content_hash(content: Any) -> str:
    """Deterministic short hash of a document. Never stores raw content."""
    raw = content if isinstance(content, str) else str(getattr(content, "content", "") or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ═════════════════════════════════════════════════════════════════════════════
# 5.14.A — KG write authority report (read-only audit)
# ═════════════════════════════════════════════════════════════════════════════

# Documented KG write sites outside the KAE. `direct_markers` are literal
# fragments that must exist in the source for the site to count as a legacy
# bypass; `router_markers` prove the site now routes through the KG authority
# router. The boolean fields document which chain elements the write method
# carries (static analysis, verified by the router gate at runtime).
_KG_WRITE_SITES: List[Dict[str, Any]] = [
    {
        "source_component": "semantic_learning_layer",
        "write_method": "_w_node",
        "file": "backend/core/semantic_learning_layer.py",
        "write_type": WT_KG_OUTSIDE_KAE,
        "direct_markers": ["return safe_add_node("],
        "router_markers": ["write_node"],
        "has_candidate": False,
        "has_validation": False,
        "has_KAE_context": True,
        "has_provenance": False,
        "has_verified_rule": False,
    },
    {
        "source_component": "semantic_learning_layer",
        "write_method": "_w_edge",
        "file": "backend/core/semantic_learning_layer.py",
        "write_type": WT_KG_OUTSIDE_KAE,
        "direct_markers": ["return safe_add_edge("],
        "router_markers": ["write_edge"],
        "has_candidate": False,
        "has_validation": False,
        "has_KAE_context": True,
        "has_provenance": True,
        "has_verified_rule": False,
    },
    {
        "source_component": "cognitive_learning_controller",
        "write_method": "_handle_contradiction",
        "file": "backend/core/cognitive_learning_controller.py",
        "write_type": WT_KG_OUTSIDE_KAE,
        "direct_markers": ["safe_add_edge("],
        "router_markers": ["write_edge"],
        "has_candidate": False,
        "has_validation": False,
        "has_KAE_context": True,
        "has_provenance": True,
        "has_verified_rule": False,
    },
    {
        "source_component": "cognitive_learning_controller",
        "write_method": "_update_ontology",
        "file": "backend/core/cognitive_learning_controller.py",
        "write_type": WT_KG_OUTSIDE_KAE,
        "direct_markers": ["safe_add_node("],
        "router_markers": ["write_node"],
        "has_candidate": False,
        "has_validation": False,
        "has_KAE_context": True,
        "has_provenance": False,
        "has_verified_rule": False,
    },
]


@dataclass
class KGWriteAuthorityReport:
    """Audit record for one KG write method outside the KAE.

    ``classification`` is one of AUTHORIZED / LEGACY_BYPASS / BLOCKED /
    UNKNOWN. Never contains document content.
    """

    source_component: str
    write_method: str
    write_type: str
    has_candidate: bool = False
    has_validation: bool = False
    has_KAE_context: bool = False  # noqa: N815
    has_provenance: bool = False
    has_verified_rule: bool = False
    classification: str = CLASS_UNKNOWN

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_component": self.source_component,
            "write_method": self.write_method,
            "write_type": self.write_type,
            "has_candidate": self.has_candidate,
            "has_validation": self.has_validation,
            "has_KAE_context": self.has_KAE_context,
            "has_provenance": self.has_provenance,
            "has_verified_rule": self.has_verified_rule,
            "classification": self.classification,
        }


def _classify_site(source: str, site: Dict[str, Any]) -> str:
    """Classify a write site from its source text (read-only)."""
    direct = any(m in source for m in site["direct_markers"])
    routed = any(m in source for m in site["router_markers"])
    if direct and not routed:
        return CLASS_LEGACY_BYPASS
    if routed and not direct:
        return CLASS_AUTHORIZED
    if direct:
        return CLASS_LEGACY_BYPASS  # raw write still present
    if routed:
        return CLASS_AUTHORIZED
    return CLASS_UNKNOWN


def build_kg_write_authority_report() -> List[KGWriteAuthorityReport]:
    """5.14.A — Audit every documented KG write method outside the KAE.

    Pure analysis: reads the target source files and verifies the documented
    markers. Never modifies the code, the memory or the KG.
    """
    reports: List[KGWriteAuthorityReport] = []
    for site in _KG_WRITE_SITES:
        src = _read_source(site["file"])
        reports.append(KGWriteAuthorityReport(
            source_component=site["source_component"],
            write_method=site["write_method"],
            write_type=site["write_type"],
            has_candidate=site["has_candidate"],
            has_validation=site["has_validation"],
            has_KAE_context=site["has_KAE_context"],
            has_provenance=site["has_provenance"],
            has_verified_rule=site["has_verified_rule"],
            classification=_classify_site(src, site),
        ))
    return reports


def classify_write_attempt(
    *,
    enabled: bool = False,
    allowed: bool = False,
    direct_write: bool = False,
    block_reason: str = "",
) -> str:
    """Classify a runtime write attempt for the audit log.

    LEGACY_BYPASS when the flag is OFF (the legacy direct-write semantics are
    in effect); AUTHORIZED when the flag is ON and the gate allowed the write;
    BLOCKED when the flag is ON and the gate refused it; UNKNOWN otherwise.
    """
    if not enabled:
        return CLASS_LEGACY_BYPASS
    if not allowed:
        return CLASS_BLOCKED
    if direct_write:
        return CLASS_LEGACY_BYPASS
    return CLASS_AUTHORIZED


def kg_write_bypass_open(report: Optional[List[KGWriteAuthorityReport]] = None) -> bool:
    """True when any documented KG write site is still a legacy bypass."""
    report = report if report is not None else build_kg_write_authority_report()
    return any(r.classification == CLASS_LEGACY_BYPASS for r in report)


# ═════════════════════════════════════════════════════════════════════════════
# 5.14.B — KG authority safety gate
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KGAuthoritySafetyGate:
    """Safety gate for the KG authority migration. Default mode is LEGACY.

    Rules:
      * flag OFF → LEGACY (default path, byte-identical behaviour);
      * flag ON and safe → PILOT (controlled activation);
      * flag ON and any unsafe signal (blocked KG writes, missing chain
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
        unsafe_write_count: int = 0,
        missing_validation_count: int = 0,
        missing_provenance_count: int = 0,
        missing_kae_context_count: int = 0,
        rollback_test_passed: bool = False,
        flag_enabled: bool = False,
    ) -> str:
        """Evaluate readiness. Returns the resolved mode and records it."""
        reasons: List[str] = []
        if unsafe_write_count > 0:
            reasons.append("unsafe_writes_present")
        if missing_validation_count > 0:
            reasons.append("missing_validation")
        if missing_provenance_count > 0:
            reasons.append("missing_provenance")
        if missing_kae_context_count > 0:
            reasons.append("missing_kae_context")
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
            "unsafe_write_count": unsafe_write_count,
            "missing_validation_count": missing_validation_count,
            "missing_provenance_count": missing_provenance_count,
            "missing_kae_context_count": missing_kae_context_count,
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


def evaluate_kg_authority_gate_from_report(
    report: Optional[List[KGWriteAuthorityReport]] = None,
    *,
    flag_enabled: bool = False,
    rollback_test_passed: bool = False,
) -> Tuple[str, List[str]]:
    """Evaluate the safety gate using the live audit report (read-only)."""
    report = report if report is not None else build_kg_write_authority_report()
    open_bypasses = [r for r in report if r.classification == CLASS_LEGACY_BYPASS]
    gate = KGAuthoritySafetyGate()
    mode = gate.evaluate(
        unsafe_write_count=len(open_bypasses),
        missing_validation_count=len([r for r in report if not r.has_validation]),
        missing_provenance_count=len([r for r in report if not r.has_provenance]),
        missing_kae_context_count=len([r for r in report if not r.has_KAE_context]),
        rollback_test_passed=rollback_test_passed,
        flag_enabled=flag_enabled,
    )
    return mode, list(gate.blocking_reasons)


# ═════════════════════════════════════════════════════════════════════════════
# 5.14.C — KG authority metrics
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KGAuthorityMetrics:
    """Counters for every write attempt routed through the KG authority."""

    total_attempts: int = 0
    allowed_writes: int = 0
    blocked_writes: int = 0
    legacy_writes_detected: int = 0
    missing_validation: int = 0
    missing_provenance: int = 0
    missing_KAE_context: int = 0  # noqa: N815
    unsafe_write_count: int = 0

    def record_attempt(
        self,
        *,
        allowed: bool = False,
        legacy: bool = False,
        block_reason: str = "",
    ) -> None:
        self.total_attempts += 1
        if legacy:
            self.legacy_writes_detected += 1
            return
        if allowed:
            self.allowed_writes += 1
            return
        self.blocked_writes += 1
        if "missing_validation" in block_reason or "missing_candidate" in block_reason:
            self.missing_validation += 1
        if "missing_provenance" in block_reason:
            self.missing_provenance += 1
        if "missing_kae_context" in block_reason:
            self.missing_KAE_context += 1
        if "unsafe_write" in block_reason:
            self.unsafe_write_count += 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_attempts": self.total_attempts,
            "allowed_writes": self.allowed_writes,
            "blocked_writes": self.blocked_writes,
            "legacy_writes_detected": self.legacy_writes_detected,
            "missing_validation": self.missing_validation,
            "missing_provenance": self.missing_provenance,
            "missing_KAE_context": self.missing_KAE_context,
            "unsafe_write_count": self.unsafe_write_count,
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.14.D — Append-only audit log
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KGAuthorityAuditEvent:
    """Audit event. NEVER stores document content — only a content hash."""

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


class KGAuthorityAuditLog:
    """Append-only audit log. Events are never edited, removed or re-ordered."""

    def __init__(self) -> None:
        self._events: List[KGAuthorityAuditEvent] = []

    def append(self, event: KGAuthorityAuditEvent) -> None:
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
    ) -> KGAuthorityAuditEvent:
        event = KGAuthorityAuditEvent(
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

    def events(self) -> List[KGAuthorityAuditEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)

    def as_dicts(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._events]
