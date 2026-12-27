"""FASE 5.7 — Knowledge Pilot evaluation & controlled rollout decision.

This phase produces EVIDENCE to decide (keep legacy / extend pilot / extend
shadow / block rollout). It never changes legacy behaviour, never activates
rollout automatically, and never modifies the legacy pipeline, consumers,
CandidateStore, ValidationPipeline or KnowledgeState.

  * :class:`KnowledgePilotEvaluationReport`   — 5.7.A read-only report
  * :class:`KnowledgeQualityComparison`       — 5.7.B legacy vs knowledge diff
  * :func:`evaluate_acceptance`               — 5.7.C PILOT_READY / NEEDS_REVIEW
    / BLOCKED diagnostics (no activation)
  * :func:`rollout_percent`                   — 5.7.D allowlist of percents
  * :class:`PilotAuditLog`                    — 5.7.E append-only audit
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# ── Env ─────────────────────────────────────────────────────────────────────
ENV_ROLLOUT_PERCENT = "KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT"

VALID_ROLLOUT_PERCENTS = (0, 5, 10, 25, 50, 100)

# Acceptance statuses.
STATUS_READY = "PILOT_READY"
STATUS_REVIEW = "PILOT_NEEDS_REVIEW"
STATUS_BLOCKED = "PILOT_BLOCKED"
STATUS_ENUM = (STATUS_READY, STATUS_REVIEW, STATUS_BLOCKED)


# ── 5.7.A Evaluation report ─────────────────────────────────────────────────
@dataclass
class KnowledgePilotEvaluationReport:
    """Read-only quantitative snapshot of the pilot. No actions taken."""

    total_documents: int = 0
    legacy_processed: int = 0
    pilot_processed: int = 0
    shadow_processed: int = 0

    candidates_created: int = 0
    candidates_validated: int = 0
    candidates_rejected: int = 0

    validation_rate: float = 0.0
    consolidation_allowed: int = 0
    consolidation_blocked: int = 0

    provenance_complete: bool = False
    unsafe_write_detected: int = 0

    knowledge_state_updates: int = 0
    rollback_events: int = 0
    generated_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_documents": self.total_documents,
            "legacy_processed": self.legacy_processed,
            "pilot_processed": self.pilot_processed,
            "shadow_processed": self.shadow_processed,
            "candidates_created": self.candidates_created,
            "candidates_validated": self.candidates_validated,
            "candidates_rejected": self.candidates_rejected,
            "validation_rate": round(self.validation_rate, 4),
            "consolidation_allowed": self.consolidation_allowed,
            "consolidation_blocked": self.consolidation_blocked,
            "provenance_complete": self.provenance_complete,
            "unsafe_write_detected": self.unsafe_write_detected,
            "knowledge_state_updates": self.knowledge_state_updates,
            "rollback_events": self.rollback_events,
            "generated_at": self.generated_at,
        }


def _safe_rate(validated: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return validated / float(total)


def build_evaluation_report(
    candidate_store: Any = None,
    *, legacy_processed: int = 0, pilot_processed: int = 0,
    shadow_processed: int = 0, consolidation_allowed: int = 0,
    consolidation_blocked: int = 0, unsafe_write_detected: int = 0,
    knowledge_state_updates: int = 0, rollback_events: int = 0,
    provenance_complete: bool = False,
) -> KnowledgePilotEvaluationReport:
    """Build the report from supplied counters (read-only)."""
    created = validated = rejected = 0
    if candidate_store is not None:
        try:
            created = int(candidate_store.total())
        except Exception:
            created = 0
        try:
            validated = int(candidate_store.validated())
        except Exception:
            validated = 0
        rejected = max(0, created - validated)
    report = KnowledgePilotEvaluationReport(
        total_documents=legacy_processed + pilot_processed + shadow_processed,
        legacy_processed=legacy_processed,
        pilot_processed=pilot_processed,
        shadow_processed=shadow_processed,
        candidates_created=created,
        candidates_validated=validated,
        candidates_rejected=rejected,
        validation_rate=_safe_rate(validated, created),
        consolidation_allowed=consolidation_allowed,
        consolidation_blocked=consolidation_blocked,
        provenance_complete=bool(provenance_complete),
        unsafe_write_detected=unsafe_write_detected,
        knowledge_state_updates=knowledge_state_updates,
        rollback_events=rollback_events,
    )
    return report


# ── 5.7.B Quality comparison ────────────────────────────────────────────────
@dataclass
class KnowledgeQualityComparison:
    """Read-only quality comparison between the two paths."""

    legacy_quality_risks: List[str] = field(default_factory=list)
    knowledge_quality_gains: List[str] = field(default_factory=list)
    validation_improvement: float = 0.0
    unsafe_consolidation_difference: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "legacy_quality_risks": list(self.legacy_quality_risks),
            "knowledge_quality_gains": list(self.knowledge_quality_gains),
            "validation_improvement": round(self.validation_improvement, 4),
            "unsafe_consolidation_difference": self.unsafe_consolidation_difference,
        }


def compare_quality(
    *,
    legacy_output: Optional[Dict[str, Any]] = None,
    knowledge_output: Optional[Dict[str, Any]] = None,
    unsafe_legacy_writes: int = 0,
    unsafe_knowledge_writes: int = 0,
) -> KnowledgeQualityComparison:
    """Read-only comparison. Neither input is mutated."""
    legacy = legacy_output or {}
    knowledge = knowledge_output or {}
    cmp_ = KnowledgeQualityComparison()

    # Legacy risks.
    if not legacy.get("validation"):
        cmp_.legacy_quality_risks.append("missing_validation")
    if not legacy.get("provenance"):
        cmp_.legacy_quality_risks.append("missing_provenance")
    if legacy.get("memory_writes", 0):
        cmp_.legacy_quality_risks.append("memory_writes_without_chain")

    # Knowledge gains.
    if knowledge.get("validated"):
        cmp_.knowledge_quality_gains.append("validation_done")
    if knowledge.get("provenance"):
        cmp_.knowledge_quality_gains.append("provenance_present")
    if knowledge.get("kg_verified"):
        cmp_.knowledge_quality_gains.append("kg_verified_writes")

    # Validation improvement: knowledge validated rate vs legacy (if any).
    legacy_v = int(legacy.get("validated", 0))
    know_v = int(knowledge.get("validated", 0))
    cmp_.validation_improvement = max(0.0, float(know_v - legacy_v))
    cmp_.unsafe_consolidation_difference = int(unsafe_legacy_writes - unsafe_knowledge_writes)
    return cmp_


# ── 5.7.C Acceptance rules ──────────────────────────────────────────────────
def evaluate_acceptance(
    report: KnowledgePilotEvaluationReport,
    *,
    validation_threshold: float = 0.5,
    rollback_test_ok: bool = True,
    provenance_loss: bool = False,
    unverified_consolidation: bool = False,
) -> str:
    """Classify the pilot (diagnostics only — never activates rollout).

    * READY  — validation_rate >= threshold, provenance complete, no unsafe
               writes, no unverified consolidation, rollback test ok.
    * NEEDS_REVIEW — insufficient validation / incomplete data / warnings.
    * BLOCKED — consolidation occurred outside KnowledgeState, provenance loss,
                or unexpected side effects.
    """
    if unverified_consolidation or provenance_loss:
        return STATUS_BLOCKED
    if report.unsafe_write_detected > 0:
        return STATUS_BLOCKED
    if not report.provenance_complete:
        return STATUS_REVIEW
    if report.validation_rate < validation_threshold:
        return STATUS_REVIEW
    if not rollback_test_ok:
        return STATUS_REVIEW
    return STATUS_READY


# ── 5.7.D Controlled rollout config ─────────────────────────────────────────
def rollout_percent() -> int:
    """Current rollout percentage (validated against the allowlist).

    Amitted values: 0 / 5 / 10 / 25 / 50 / 100. Default is 0.
    A value of 0 means LEGACY. A value >0 applies ONLY to authorised domains.
    100 is never applied automatically.
    """
    raw = os.environ.get(ENV_ROLLOUT_PERCENT, "").strip()
    if not raw:
        return 0
    try:
        value = int(raw)
    except ValueError:
        return 0
    if value not in VALID_ROLLOUT_PERCENTS:
        return 0
    return value


def is_rollout_active() -> bool:
    return rollout_percent() > 0


# ── 5.7.E Pilot audit (append-only) ─────────────────────────────────────────
@dataclass
class PilotAuditEvent:
    """Immutable, append-only audit record. NEVER stores document content and
    NEVER writes to cognitive memory."""

    timestamp: float
    document_source: str = ""
    selected_mode: str = "legacy"
    decision: str = ""
    validation_status: str = ""
    consolidation_result: str = ""
    block_reason: str = ""
    pipeline_version: str = "5.7"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "document_source": self.document_source,
            "selected_mode": self.selected_mode,
            "decision": self.decision,
            "validation_status": self.validation_status,
            "consolidation_result": self.consolidation_result,
            "block_reason": self.block_reason,
            "pipeline_version": self.pipeline_version,
        }


class PilotAuditStore:
    """Append-only audit store. Records are never edited or re-ordered."""

    def __init__(self) -> None:
        self._events: List[PilotAuditEvent] = []

    def append(
        self,
        *,
        document_source: str = "", selected_mode: str = "legacy",
        decision: str = "", validation_status: str = "",
        consolidation_result: str = "", block_reason: str = "",
    ) -> PilotAuditEvent:
        event = PilotAuditEvent(
            timestamp=time.time(),
            document_source=document_source,
            selected_mode=selected_mode,
            decision=decision,
            validation_status=validation_status,
            consolidation_result=consolidation_result,
            block_reason=block_reason,
        )
        self._events.append(event)
        return event

    def events(self) -> List[PilotAuditEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)

    def clear(self) -> None:
        # Only for test isolation; production events are append-only.
        self._events = []
