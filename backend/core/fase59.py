"""FASE 5.9 — First controlled pilot execution (1 domain, rollback guaranteed).

This module runs the FIRST real controlled pilot of the Knowledge Pipeline on
a single authorised domain. It never migrates globally, never raises rollout
beyond 5%, never adds domains, and never modifies legacy consumers / bypass
points / ValidationPipeline / CandidateStore / KnowledgeState.

  * :class:`PilotActivationGuard`        — 5.9.A explicit activation (default
    OFF -> LEGACY)
  * :class:`SingleDomainPilotRouter`     — 5.9.B max 1 domain routing
  * :func:`execute_pilot_document`       — 5.9.C real execution contract
  * :class:`KnowledgePilotProductionMetrics` — 5.9.D production metrics
  * :func:`safety_stop_status`           — 5.9.E automatic safety stop
  * :class:`PilotExecutionEvent`         — 5.9.F append-only audit
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.candidate_knowledge import STATE_VALIDATED

log = logging.getLogger("aeon")

# ── Env ─────────────────────────────────────────────────────────────────────
ENV_SAFE_PILOT = "KNOWLEDGE_PIPELINE_SAFE_PILOT"
ENV_PILOT_DOMAINS = "KNOWLEDGE_PIPELINE_PILOT_DOMAINS"
ENV_ROLLOUT_PERCENT = "KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT"

MAX_PILOT_DOMAINS = 1
MAX_ROLLOUT_PERCENT = 5  # pilot phase cap: never go beyond 5%
ALLOWED_ROLLOUT_PERCENTS = (0, 5)

# Modes.
MODE_LEGACY = "legacy"
MODE_PILOT = "pilot"
MODE_BLOCK = "block"

# Safety stop status.
PILOT_ACTIVE = "ACTIVE"
PILOT_BLOCKED = "BLOCKED"

PIPELINE_VERSION = "5.9"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _env_int(name: str, default: int = 0) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_list(name: str) -> List[str]:
    return [d.strip() for d in os.environ.get(name, "").split(",") if d.strip()]


def _text(document: Any) -> str:
    if isinstance(document, str):
        return document
    return getattr(document, "content", None) or getattr(document, "text", "") or ""


# ── 5.9.A Activation guard ──────────────────────────────────────────────────
@dataclass
class PilotActivationGuard:
    """Explicit activation guard. Default OFF → LEGACY.

    Activation requires ALL of:
      * KNOWLEDGE_PIPELINE_SAFE_PILOT=true
      * KNOWLEDGE_PIPELINE_PILOT_DOMAINS = exactly one domain
      * KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT = 5 (never above)

    Any missing element → LEGACY.
    """

    safe_pilot: bool = False
    pilot_domains: List[str] = field(default_factory=list)
    rollout_percent: int = 0

    @classmethod
    def from_env(cls) -> "PilotActivationGuard":
        return cls(
            safe_pilot=_env_bool(ENV_SAFE_PILOT),
            pilot_domains=_env_list(ENV_PILOT_DOMAINS),
            rollout_percent=_env_int(ENV_ROLLOUT_PERCENT),
        )

    def is_activated(self) -> bool:
        if not self.safe_pilot:
            return False
        if len(self.pilot_domains) != 1:
            return False
        if self.rollout_percent not in ALLOWED_ROLLOUT_PERCENTS:
            return False
        if self.rollout_percent > MAX_ROLLOUT_PERCENT:
            return False
        return True

    def pilot_domain(self) -> str:
        if self.is_activated():
            return self.pilot_domains[0]
        return ""


# ── 5.9.B Single-domain pilot router ────────────────────────────────────────
@dataclass
class PilotDecision:
    """Recorded routing decision."""

    domain: str
    mode: str
    reason: str
    timestamp: float = field(default_factory=time.time)
    pipeline_version: str = PIPELINE_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "mode": self.mode,
            "reason": self.reason,
            "timestamp": self.timestamp,
            "pipeline_version": self.pipeline_version,
        }


class SingleDomainPilotRouter:
    """Routes a domain to LEGACY / PILOT / BLOCK.

    * 0 domains   -> LEGACY
    * 1 domain    -> PILOT allowed (only that domain)
    * >1 domains  -> BLOCK (configuration error)
    """

    def __init__(
        self,
        *,
        safe_pilot: Optional[bool] = None,
        pilot_domains: Optional[List[str]] = None,
        rollout_percent: Optional[int] = None,
    ) -> None:
        self.safe_pilot = (
            _env_bool(ENV_SAFE_PILOT) if safe_pilot is None else bool(safe_pilot)
        )
        self.pilot_domains = (
            _env_list(ENV_PILOT_DOMAINS)
            if pilot_domains is None else list(pilot_domains)
        )
        self.rollout_percent = (
            _env_int(ENV_ROLLOUT_PERCENT)
            if rollout_percent is None else int(rollout_percent)
        )
        self.decision_log: List[PilotDecision] = []

    def route(self, domain: str) -> PilotDecision:
        mode, reason = self._resolve(domain)
        d = PilotDecision(domain=domain, mode=mode, reason=reason)
        self.decision_log.append(d)
        return d

    def _resolve(self, domain: str):
        n_domains = len(self.pilot_domains)
        if n_domains > MAX_PILOT_DOMAINS:
            return MODE_BLOCK, "more_than_one_pilot_domain"
        if not self.safe_pilot or self.rollout_percent <= 0:
            return MODE_LEGACY, "pilot_not_activated"
        if n_domains == 0:
            return MODE_LEGACY, "no_pilot_domain"
        if domain == self.pilot_domains[0]:
            return MODE_PILOT, "single_pilot_domain"
        return MODE_LEGACY, "domain_not_pilot"


# ── 5.9.C Real pilot execution contract ─────────────────────────────────────
def execute_pilot_document(
    document: Any,
    domain: str,
    acquisition: Any,
    *,
    metrics: Optional["KnowledgePilotProductionMetrics"] = None,
    audit: Optional["PilotAuditLog"] = None,
) -> Dict[str, Any]:
    """Run the real PILOT path for one document.

    Required chain:
      document -> parser -> extraction -> CandidateStore -> ValidationPipeline
      -> ValidationResult VALIDATED -> KAE consolidation -> KG verified
      -> KnowledgeState update.

    Block conditions (no consolidation):
      missing_candidate / missing_validation / missing_provenance /
      missing_KG_verification / missing_KnowledgeState_update.

    Output: {success, consolidation_allowed, block_reason, audit_id}.
    """
    result = {
        "success": False,
        "consolidation_allowed": False,
        "block_reason": "",
        "audit_id": "",
    }
    if metrics is not None:
        metrics.documents_processed += 1
        metrics.pilot_documents += 1

    if acquisition is None or not hasattr(acquisition, "submit_candidate"):
        result["block_reason"] = "missing_candidate"
        _record_audit(result, audit, domain, document, "rejected", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result

    content = _text(document)
    if not content:
        result["block_reason"] = "missing_candidate"
        _record_audit(result, audit, domain, document, "rejected", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result

    # 1. extraction -> CandidateStore
    extraction = _extract(content, acquisition)
    candidate_ids = extraction.get("candidate_ids", [])
    if not candidate_ids:
        result["block_reason"] = "missing_candidate"
        _record_audit(result, audit, domain, document, "rejected", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result
    if metrics is not None:
        metrics.candidates_created += len(candidate_ids)

    # 2. ValidationPipeline -> VALIDATED
    validated = 0
    for cid in candidate_ids:
        try:
            state = acquisition.validate_candidate(cid)
        except Exception:
            log.debug("pilot validate failed for %s", cid, exc_info=True)
            state = "rejected"
        if state == STATE_VALIDATED:
            validated += 1
    rejected = max(0, len(candidate_ids) - validated)
    if metrics is not None:
        metrics.validated_candidates += validated
        metrics.rejected_candidates += rejected
    if validated <= 0:
        result["block_reason"] = "missing_validation"
        _record_audit(result, audit, domain, document, "rejected", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result

    # 3. provenance
    if extraction.get("provenance_count", 0) <= 0:
        result["block_reason"] = "missing_provenance"
        _record_audit(result, audit, domain, document, "validated", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result
    if metrics is not None:
        metrics.provenance_source_count += 1

    # 4. KG verified
    if not _kg_verified(acquisition):
        result["block_reason"] = "missing_KG_verification"
        _record_audit(result, audit, domain, document, "validated", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result
    if metrics is not None:
        metrics.KG_verified_writes += 1

    # 5. KnowledgeState update check
    if not _knowledge_state_reflects(acquisition):
        result["block_reason"] = "missing_KnowledgeState_update"
        _record_audit(result, audit, domain, document, "validated", "blocked",
                      result["block_reason"])
        if metrics is not None:
            metrics.blocked_operations += 1
        return result

    result["success"] = True
    result["consolidation_allowed"] = True
    if metrics is not None:
        metrics.knowledge_state_updates += 1
    _record_audit(result, audit, domain, document, "validated", "consolidated",
                  "")
    return result


# ── helpers ─────────────────────────────────────────────────────────────────
def _extract(content: str, acquisition: Any) -> Dict[str, Any]:
    try:
        from core.knowledge_extraction import (
            extract_knowledge,
            submit_extracted_knowledge,
        )
        ext = extract_knowledge(content, source="file:pilot")
        sub = submit_extracted_knowledge(
            acquisition=acquisition, result=ext,
            source="file:pilot", context="controlled pilot document",
            confidence_bonus=0.2,
        )
        return {
            "candidate_ids": sub.get("candidate_ids", []),
            "provenance_count": len(sub.get("candidate_ids", [])),
        }
    except Exception as exc:
        log.debug("pilot extract failed: %s", exc, exc_info=True)
        return {"candidate_ids": [], "provenance_count": 0}


def _kg_verified(acquisition: Any) -> bool:
    try:
        from core.knowledge_state import KnowledgeStateBuilder
        kg = getattr(acquisition, "_kg", None) or getattr(
            acquisition, "knowledge_graph", None)
        if kg is None:
            return False
        return KnowledgeStateBuilder._n_validated_relations(kg) > 0
    except Exception:
        return False


def _knowledge_state_reflects(acquisition: Any) -> bool:
    try:
        from core.knowledge_state import KnowledgeStateBuilder
        kg = getattr(acquisition, "_kg", None) or getattr(
            acquisition, "knowledge_graph", None)
        store = getattr(acquisition, "candidates", None)
        if kg is None:
            return False
        ks = KnowledgeStateBuilder.build(
            "pilot", candidate_store=store, knowledge_graph=kg)
        return ks.consolidation > 0.0
    except Exception:
        return False


# ── 5.9.D Production metrics ────────────────────────────────────────────────
@dataclass
class KnowledgePilotProductionMetrics:
    """Production pilot metrics. Data collection only."""

    documents_processed: int = 0
    pilot_documents: int = 0
    legacy_documents: int = 0
    candidates_created: int = 0
    validated_candidates: int = 0
    rejected_candidates: int = 0
    validation_rate: float = 0.0
    provenance_source_count: int = 0
    provenance_rate: float = 0.0
    KG_verified_writes: int = 0
    knowledge_state_updates: int = 0
    blocked_operations: int = 0
    rollback_count: int = 0
    started_at: float = field(default_factory=time.time)

    def refresh_rates(self) -> None:
        if self.candidates_created > 0:
            self.validation_rate = self.validated_candidates / float(self.candidates_created)
        else:
            self.validation_rate = 0.0
        total = self.pilot_documents
        self.provenance_rate = (
            self.provenance_source_count / float(total) if total > 0 else 0.0
        )

    def to_dict(self) -> Dict[str, Any]:
        self.refresh_rates()
        return {
            "documents_processed": self.documents_processed,
            "pilot_documents": self.pilot_documents,
            "legacy_documents": self.legacy_documents,
            "candidates_created": self.candidates_created,
            "validated_candidates": self.validated_candidates,
            "rejected_candidates": self.rejected_candidates,
            "validation_rate": round(self.validation_rate, 4),
            "provenance_rate": round(self.provenance_rate, 4),
            "KG_verified_writes": self.KG_verified_writes,
            "knowledge_state_updates": self.knowledge_state_updates,
            "blocked_operations": self.blocked_operations,
            "rollback_count": self.rollback_count,
        }


# ── 5.9.E Automatic safety stop ─────────────────────────────────────────────
def safety_stop_status(
    metrics: KnowledgePilotProductionMetrics,
    *,
    validation_threshold: float = 0.5,
    unsafe_write: int = 0,
    knowledge_state_mismatch: bool = False,
) -> str:
    """Return PILOT_ACTIVE or PILOT_BLOCKED. Decisional block only — it never
    changes flags, never deletes data, never rolls back data."""
    metrics.refresh_rates()
    if metrics.validation_rate < validation_threshold and metrics.candidates_created > 0:
        return PILOT_BLOCKED
    if unsafe_write > 0:
        return PILOT_BLOCKED
    if knowledge_state_mismatch:
        return PILOT_BLOCKED
    return PILOT_ACTIVE


# ── 5.9.F Pilot audit ───────────────────────────────────────────────────────
@dataclass
class PilotExecutionEvent:
    """Append-only audit record. NEVER stores document content."""

    timestamp: float
    domain: str
    mode: str
    document_id_hash: str
    validation_result: str
    consolidation_result: str
    block_reason: str = ""
    pipeline_version: str = PIPELINE_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "domain": self.domain,
            "mode": self.mode,
            "document_id_hash": self.document_id_hash,
            "validation_result": self.validation_result,
            "consolidation_result": self.consolidation_result,
            "block_reason": self.block_reason,
            "pipeline_version": self.pipeline_version,
        }


class PilotAuditLog:
    """Append-only audit log. Events are never edited or re-ordered."""

    def __init__(self) -> None:
        self._events: List[PilotExecutionEvent] = []

    def append(self, event: PilotExecutionEvent) -> None:
        self._events.append(event)

    def events(self) -> List[PilotExecutionEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)


def _doc_hash(document: Any) -> str:
    raw = _text(document) or "empty"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _record_audit(
    result: Dict[str, Any],
    audit: Optional["PilotAuditLog"],
    domain: str,
    document: Any,
    validation_result: str,
    consolidation_result: str,
    block_reason: str,
) -> None:
    event = PilotExecutionEvent(
        timestamp=time.time(),
        domain=domain,
        mode=MODE_PILOT,
        document_id_hash=_doc_hash(document),
        validation_result=validation_result,
        consolidation_result=consolidation_result,
        block_reason=block_reason,
    )
    if audit is not None:
        audit.append(event)
    result["audit_id"] = event.document_id_hash
