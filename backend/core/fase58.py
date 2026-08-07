"""FASE 5.8 — Controlled shadow expansion & first pilot evidence collection.

This phase collects REAL evidence about the Knowledge Pipeline behaviour while
LEGACY keeps running. It never migrates production, never activates rollout,
never writes to the real KG/memory/KnowledgeState, and never modifies
consumers or the legacy bypass points.

  * :class:`ShadowEvidenceRecord`      — 5.8.A per-run shadow evidence
  * :func:`run_controlled_shadow`      — 5.8.A shadow runner (isolated)
  * :func:`shadow_domains`             — 5.8.B SHADOW_DOMAINS allowlist
  * :class:`ShadowEvidenceEvaluator`   — 5.8.C evidence classification
  * :func:`pilot_domain_allowlist`     — 5.8.D first-pilot preparation
  * :class:`KnowledgeEvidenceDashboard`— 5.8.E aggregated evidence report
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# ── Env ─────────────────────────────────────────────────────────────────────
ENV_SHADOW_DOMAINS = "KNOWLEDGE_PIPELINE_SHADOW_DOMAINS"
ENV_PILOT_DOMAINS = "KNOWLEDGE_PIPELINE_PILOT_DOMAINS"

# Max pilot domains allowed for the FIRST controlled pilot.
MAX_PILOT_DOMAINS = 1

# Evidence statuses.
STATUS_INSUFFICIENT = "INSUFFICIENT_DATA"
STATUS_COLLECTING = "COLLECTING"
STATUS_EVALUABLE = "EVALUABLE"
STATUS_READY = "READY_FOR_PILOT_REVIEW"


def _env_list(name: str) -> List[str]:
    return [d.strip() for d in os.environ.get(name, "").split(",") if d.strip()]


def shadow_domains() -> List[str]:
    """5.8.B — allowlist of domains where shadow runs are permitted.
    Empty list → no shadow active. A present domain → shadow allowed."""
    return _env_list(ENV_SHADOW_DOMAINS)


def is_shadow_domain(domain: str) -> bool:
    return bool(domain) and domain in shadow_domains()


# ── 5.8.A Shadow evidence record ────────────────────────────────────────────
@dataclass
class ShadowEvidenceRecord:
    """Per-document evidence from a shadow run. Read-only, never persisted
    into the cognitive memory, never written to the real KG."""

    source: str = ""
    document_type: str = ""
    candidates_created: int = 0
    validated: int = 0
    rejected: int = 0
    provenance_complete: bool = False
    validation_rate: float = 0.0
    consolidation_possible: bool = False
    blocked_reason: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "document_type": self.document_type,
            "candidates_created": self.candidates_created,
            "validated": self.validated,
            "rejected": self.rejected,
            "provenance_complete": self.provenance_complete,
            "validation_rate": round(self.validation_rate, 4),
            "consolidation_possible": self.consolidation_possible,
            "blocked_reason": self.blocked_reason,
            "timestamp": self.timestamp,
        }


def _rate(validated: int, created: int) -> float:
    if created <= 0:
        return 0.0
    return validated / float(created)


def run_controlled_shadow(
    content: str,
    source: str = "",
    document_type: str = "",
    *,
    allowed: bool = True,
) -> ShadowEvidenceRecord:
    """Run the Knowledge Pipeline in ISOLATION and record evidence.

    Guarantees:
      * no real KG writes (fresh isolated graph);
      * no memory writes;
      * no KnowledgeState mutation;
      * no consolidated promotion.

    If ``allowed`` is False (domain not allowlisted) nothing runs and a
    ``blocked_reason`` is recorded.
    """
    record = ShadowEvidenceRecord(source=source, document_type=document_type)
    if not allowed:
        record.blocked_reason = "domain_not_allowlisted"
        return record
    if not content or not content.strip():
        record.blocked_reason = "empty_content"
        return record

    try:
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        from core.knowledge_extraction import (
            extract_knowledge,
            submit_extracted_knowledge,
        )

        isolated_kg = EnhancedKnowledgeGraph()
        isolated_kae = KnowledgeAcquisitionEngine(knowledge_graph=isolated_kg)

        ext = extract_knowledge(content, source=f"file:{source}")
        sub = submit_extracted_knowledge(
            acquisition=isolated_kae, result=ext,
            source=f"file:{source}", context="shadow evidence run",
            confidence_bonus=0.2,
        )
        cids = sub.get("candidate_ids", [])
        record.candidates_created = len(cids)
        record.provenance_complete = len(cids) > 0

        validated = 0
        for cid in cids:
            try:
                state = isolated_kae.validate_candidate(cid)
            except Exception:
                state = "rejected"
            if state == "validated":
                validated += 1
        record.validated = validated
        record.rejected = max(0, record.candidates_created - validated)
        record.validation_rate = _rate(validated, record.candidates_created)
        # Consolidation would be possible only with the full chain.
        record.consolidation_possible = (
            record.validated > 0 and record.provenance_complete
        )
    except Exception as exc:
        log.debug("run_controlled_shadow failed: %s", exc, exc_info=True)
        record.blocked_reason = str(exc)[:300]
    return record


# ── 5.8.C Evidence evaluator ────────────────────────────────────────────────
@dataclass
class ShadowEvidenceEvaluator:
    """Classifies the collected shadow evidence. Never activates anything."""

    min_documents_evaluable: int = 5
    validation_threshold: float = 0.5

    def classify(
        self,
        *,
        documents_processed: int = 0,
        candidates_created: int = 0,
        validated: int = 0,
        provenance_complete: bool = False,
        unsafe_write_detected: int = 0,
    ) -> str:
        """Return one of INSUFFICIENT_DATA / COLLECTING / EVALUABLE /
        READY_FOR_PILOT_REVIEW."""
        if documents_processed <= 0:
            return STATUS_INSUFFICIENT
        if documents_processed < self.min_documents_evaluable:
            return STATUS_COLLECTING
        if candidates_created <= 0:
            return STATUS_EVALUABLE  # measurable but empty
        rate = _rate(validated, candidates_created)
        if rate >= self.validation_threshold and provenance_complete and unsafe_write_detected == 0:
            return STATUS_READY
        return STATUS_EVALUABLE


# ── 5.8.D First pilot domain preparation ────────────────────────────────────
def pilot_domain_allowlist() -> List[str]:
    """5.8.D — allowlist for the first controlled pilot.

    Maximum 1 domain. If more than one is configured, the list is BLOCKED
    (returns []) to force an explicit single-domain decision.
    """
    domains = _env_list(ENV_PILOT_DOMAINS)
    if len(domains) > MAX_PILOT_DOMAINS:
        log.warning(
            "pilot allowlist has %d domains (max %d) — blocked",
            len(domains), MAX_PILOT_DOMAINS,
        )
        return []
    return domains


# ── 5.8.E Evidence dashboard ────────────────────────────────────────────────
@dataclass
class KnowledgeEvidenceDashboard:
    """Aggregated evidence report with a single decision value."""

    period: str = ""
    documents_seen: int = 0
    shadow_runs: int = 0
    candidates: int = 0
    validated: int = 0
    rejected: int = 0
    validation_rate: float = 0.0
    provenance_rate: float = 0.0
    blocked_consolidations: int = 0
    unsafe_attempts: int = 0
    decision: str = STATUS_INSUFFICIENT
    built_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "period": self.period,
            "documents_seen": self.documents_seen,
            "shadow_runs": self.shadow_runs,
            "candidates": self.candidates,
            "validated": self.validated,
            "rejected": self.rejected,
            "validation_rate": round(self.validation_rate, 4),
            "provenance_rate": round(self.provenance_rate, 4),
            "blocked_consolidations": self.blocked_consolidations,
            "unsafe_attempts": self.unsafe_attempts,
            "decision": self.decision,
            "built_at": self.built_at,
        }


def build_evidence_dashboard(
    records: List[ShadowEvidenceRecord],
    *,
    period: str = "",
    unsafe_attempts: int = 0,
    evaluator: Optional[ShadowEvidenceEvaluator] = None,
) -> KnowledgeEvidenceDashboard:
    """Aggregate shadow evidence records into a dashboard. Read-only."""
    evaluator = evaluator or ShadowEvidenceEvaluator()
    shadow_runs = [r for r in records if not r.blocked_reason]
    blocked = len(records) - len(shadow_runs)
    candidates = sum(r.candidates_created for r in shadow_runs)
    validated = sum(r.validated for r in shadow_runs)
    rejected = sum(r.rejected for r in shadow_runs)
    prov_ok = sum(1 for r in shadow_runs if r.provenance_complete)
    prov_rate = (prov_ok / len(shadow_runs)) if shadow_runs else 0.0
    decision = evaluator.classify(
        documents_processed=len(shadow_runs),
        candidates_created=candidates,
        validated=validated,
        provenance_complete=prov_rate >= 1.0,
        unsafe_write_detected=unsafe_attempts,
    )
    return KnowledgeEvidenceDashboard(
        period=period,
        documents_seen=len(records),
        shadow_runs=len(shadow_runs),
        candidates=candidates,
        validated=validated,
        rejected=rejected,
        validation_rate=_rate(validated, candidates) if candidates else 0.0,
        provenance_rate=prov_rate,
        blocked_consolidations=blocked,
        unsafe_attempts=unsafe_attempts,
        decision=decision,
    )
