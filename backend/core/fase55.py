"""FASE 5.5 — Knowledge Pipeline controlled convergence (observability only).

All components here are additive, reversible and guarded by feature flags
(default OFF). Nothing modifies the legacy pipeline, web_files, memory,
consumers, CandidateStore schema or the ValidationPipeline.

  * :class:`KnowledgeConvergenceReport`     — 5.5.A observability adapter
  * :class:`LegacyConsolidationDetector`    — 5.5.B legacy write diagnostics
  * :func:`revalidate_candidates_safe`      — 5.5.C safe historical
    re-validation (dry-run default, append-only)
  * :class:`KnowledgeMigrationDiff`         — 5.5.D shadow diff engine
  * :class:`PilotSafetyGate`                — 5.5.E pilot rollout gate
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.candidate_knowledge import (
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledgeStore,
)
from core.knowledge_state import KnowledgeStateBuilder

log = logging.getLogger("aeon")

# ── Modes (5.5.E) ───────────────────────────────────────────────────────────
MODE_LEGACY = "legacy"
MODE_SHADOW = "shadow"
MODE_PILOT = "pilot"
MODE_BLOCK = "block"

# ── Env flags (5.5.E) ───────────────────────────────────────────────────────
ENV_SAFE_PILOT = "KNOWLEDGE_PIPELINE_SAFE_PILOT"

LEGACY_BYPASS_SOURCES = {
    "web_files": "memory.consolidated.add",
    "cognitive_memory_controller": "confidence threshold promotion",
    "conversation_learning": "direct consolidated write",
}


# ── 5.5.A Observability layer ──────────────────────────────────────────────
@dataclass
class KnowledgeConvergenceReport:
    """Diagnostic report comparing the two paths. Pure observation, no
    automatic decisions."""

    legacy_path_used: bool = False
    knowledge_path_used: bool = False
    candidate_count: int = 0
    validated_count: int = 0
    rejected_count: int = 0
    consolidation_allowed: bool = False
    consolidation_block_reason: str = ""
    provenance_available: bool = False
    validation_chain_complete: bool = False
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "legacy_path_used": self.legacy_path_used,
            "knowledge_path_used": self.knowledge_path_used,
            "candidate_count": self.candidate_count,
            "validated_count": self.validated_count,
            "rejected_count": self.rejected_count,
            "consolidation_allowed": self.consolidation_allowed,
            "consolidation_block_reason": self.consolidation_block_reason,
            "provenance_available": self.provenance_available,
            "validation_chain_complete": self.validation_chain_complete,
            "timestamp": self.timestamp,
        }


def build_convergence_report(
    candidate_store: Any = None,
    knowledge_graph: Any = None,
    *,
    legacy_path_used: bool = False,
    knowledge_path_used: bool = False,
) -> KnowledgeConvergenceReport:
    """Read-only adapter that snapshots the current convergence state.

    Reads from the candidate store and the KG without writing anything.
    ``consolidation_allowed`` reflects the FULL chain requirement:
    validated candidates + KG verified + provenance available.
    """
    report = KnowledgeConvergenceReport(
        legacy_path_used=bool(legacy_path_used),
        knowledge_path_used=bool(knowledge_path_used),
    )
    if candidate_store is not None:
        try:
            report.candidate_count = int(candidate_store.total())
        except Exception:
            report.candidate_count = 0
        try:
            report.validated_count = int(candidate_store.validated())
        except Exception:
            report.validated_count = 0
        try:
            report.rejected_count = int(candidate_store.rejected())
        except Exception:
            report.rejected_count = 0

    if knowledge_graph is not None:
        try:
            kg = knowledge_graph
            verified = 0
            nodes = getattr(kg, "nodes", None) or {}
            verified = sum(1 for n in nodes.values() if getattr(n, "verified", False))
            report.provenance_available = (
                KnowledgeStateBuilder._n_provenance(kg) > 0
                or verified > 0
            )
            # The chain is complete when validated candidates exist AND the KG
            # carries verified/validated relations.
            valid_relations = KnowledgeStateBuilder._n_validated_relations(kg)
            report.validation_chain_complete = (
                report.validated_count > 0 and (verified > 0 or valid_relations > 0)
            )
        except Exception:
            report.provenance_available = False
            report.validation_chain_complete = False

    if report.validation_chain_complete and report.provenance_available:
        report.consolidation_allowed = True
        report.consolidation_block_reason = ""
    else:
        reasons = []
        if report.validated_count <= 0:
            reasons.append("no_validated_candidates")
        if not report.provenance_available:
            reasons.append("no_provenance")
        if not report.validation_chain_complete:
            reasons.append("kg_not_verified")
        report.consolidation_block_reason = ",".join(reasons)
    return report


# ── 5.5.B Legacy consolidation detection ────────────────────────────────────
@dataclass
class LegacyConsolidationRecord:
    """Diagnostic record of a legacy write (recorded, never blocked)."""

    source: str = "legacy"
    missing_candidate_id: bool = True
    missing_validation: bool = True
    missing_provenance: bool = True
    point: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "missing_candidate_id": self.missing_candidate_id,
            "missing_validation": self.missing_validation,
            "missing_provenance": self.missing_provenance,
            "point": self.point,
            "timestamp": self.timestamp,
        }


class LegacyConsolidationDetector:
    """Records diagnostics for legacy consolidated writes. Observation only:
    behaviour is never modified and nothing is blocked."""

    def __init__(self) -> None:
        self._records: List[LegacyConsolidationRecord] = []

    def record(
        self,
        *,
        point: str = "",
        has_candidate_id: bool = False,
        has_validation: bool = False,
        has_provenance: bool = False,
        source: str = "legacy",
    ) -> LegacyConsolidationRecord:
        rec = LegacyConsolidationRecord(
            source=source,
            missing_candidate_id=not has_candidate_id,
            missing_validation=not has_validation,
            missing_provenance=not has_provenance,
            point=point,
        )
        self._records.append(rec)
        return rec

    def records(self) -> List[LegacyConsolidationRecord]:
        return list(self._records)

    def count(self) -> int:
        return len(self._records)

    def unsafe_writes(self) -> List[LegacyConsolidationRecord]:
        """Writes missing ALL of the chain elements."""
        return [r for r in self._records
                if r.missing_candidate_id and r.missing_validation
                and r.missing_provenance]


# ── 5.5.C Candidate recovery safe mode ─────────────────────────────────────
def revalidate_candidates_safe(
    store: CandidateKnowledgeStore,
    *,
    source_filter: Optional[str] = None,
    max_items: Optional[int] = None,
    dry_run: bool = True,
    source_reliability_min: float = 0.9,
) -> Dict[str, Any]:
    """Re-validate historical candidates WITHOUT any loss.

    Guarantees:
      * append-only history — previous runs are never rewritten;
      * no deletion of any candidate;
      * no automatic promotion: state changes require an explicit new
        validation run (dry_run=True only reports would_promote);
      * ``source_filter`` restricts to a source prefix (e.g. 'file:'),
        ``max_items`` caps the scan.

    Output: scanned / eligible / already_validated / rejected /
    would_promote / skipped_reason.
    """
    report: Dict[str, Any] = {
        "scanned": 0,
        "eligible": 0,
        "already_validated": 0,
        "rejected": 0,
        "would_promote": 0,
        "skipped_reason": {},
    }
    scanned = 0
    for candidate in list(getattr(store, "_candidates", {}).values()):
        if max_items is not None and scanned >= max_items:
            report["skipped_reason"]["max_items"] = (
                report["skipped_reason"].get("max_items", 0) + 1
            )
            continue
        scanned += 1
        if source_filter:
            if not str(getattr(candidate, "source", "")).startswith(source_filter):
                report["skipped_reason"]["source_filter"] = (
                    report["skipped_reason"].get("source_filter", 0) + 1
                )
                continue
        prov = getattr(candidate, "provenance", None) or []
        if not prov:
            report["skipped_reason"]["no_provenance"] = (
                report["skipped_reason"].get("no_provenance", 0) + 1
            )
            continue
        if candidate.source_reliability < source_reliability_min:
            report["skipped_reason"]["low_reliability"] = (
                report["skipped_reason"].get("low_reliability", 0) + 1
            )
            continue
        report["eligible"] += 1
        if candidate.state == STATE_VALIDATED:
            report["already_validated"] += 1
            continue
        if candidate.state == STATE_REJECTED:
            report["rejected"] += 1
            # In dry-run we never mutate state or history.
            report["would_promote"] += 1
            if not dry_run:
                # Append-only audit run; state is NOT auto-promoted.
                candidate.validation_history.append({
                    "ts": time.time(),
                    "outcome": "rechecked",
                    "reason": "safe re-validation pass (FASE 5.5.C)",
                    "confidence": round(candidate.confidence, 3),
                })
    report["scanned"] = scanned
    return report


# ── 5.5.D Shadow diff engine ───────────────────────────────────────────────
@dataclass
class KnowledgeMigrationDiff:
    """Read-only comparison between the legacy and the new pipeline."""

    added_by_new_pipeline: int = 0
    missing_in_legacy: List[str] = field(default_factory=list)
    missing_validation: int = 0
    unsafe_consolidations_detected: int = 0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "added_by_new_pipeline": self.added_by_new_pipeline,
            "missing_in_legacy": self.missing_in_legacy,
            "missing_validation": self.missing_validation,
            "unsafe_consolidations_detected": self.unsafe_consolidations_detected,
            "details": self.details,
        }


def compute_migration_diff(
    legacy_output: Optional[Dict[str, Any]] = None,
    knowledge_output: Optional[Any] = None,
    *,
    detector: Optional[LegacyConsolidationDetector] = None,
) -> KnowledgeMigrationDiff:
    """Compare legacy output vs knowledge (shadow) output. Read-only.

    * added_by_new_pipeline  — candidates the new pipeline would submit;
    * missing_in_legacy      — validation/provenance that legacy lacks;
    * missing_validation     — candidates the shadow run could not validate;
    * unsafe_consolidations_detected — legacy writes without the chain.
    """
    legacy = legacy_output or {}
    knowledge = knowledge_output
    diff = KnowledgeMigrationDiff()

    if knowledge is not None:
        diff.added_by_new_pipeline = int(
            getattr(knowledge, "candidate_count", 0)
            or legacy.get("candidate_count", 0)
        )
        diff.missing_validation = int(
            getattr(knowledge, "validation_failures", 0)
        )
        prov = int(getattr(knowledge, "provenance_count", 0))
        if prov <= 0:
            diff.missing_in_legacy.append("provenance")

    if not legacy.get("candidates_validated"):
        diff.missing_in_legacy.append("validated_candidates")

    if detector is not None:
        diff.unsafe_consolidations_detected = len(detector.unsafe_writes())

    diff.details = {
        "legacy_used": bool(legacy.get("success")),
        "knowledge_candidates": (
            getattr(knowledge, "candidate_count", 0) if knowledge else 0
        ),
        "knowledge_validated": (
            getattr(knowledge, "validated_count", 0) if knowledge else 0
        ),
    }
    return diff


# ── 5.5.E Pilot safety gate ────────────────────────────────────────────────
@dataclass
class PilotSafetyGate:
    """Rollout gate. Default mode is always LEGACY."""

    safe_pilot: bool = False
    enabled: bool = False
    shadow: bool = False
    pilot_domains: List[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "PilotSafetyGate":
        raw = os.environ.get(ENV_SAFE_PILOT, "false").strip().lower()
        safe_pilot = raw in ("1", "true", "yes", "on")
        pilots = [
            d.strip()
            for d in os.environ.get("KNOWLEDGE_PIPELINE_PILOT_DOMAINS", "").split(",")
            if d.strip()
        ]
        from core.fase54 import KnowledgePipelineRolloutConfig
        cfg = KnowledgePipelineRolloutConfig.from_env()
        return cls(
            safe_pilot=safe_pilot,
            enabled=cfg.enabled,
            shadow=cfg.shadow,
            pilot_domains=pilots,
        )

    def is_pilot_domain(self, domain: str) -> bool:
        return bool(domain) and domain in (self.pilot_domains or [])

    def mode_for(self, domain: str = "") -> str:
        """Resolve mode: legacy/shadow/pilot/block. Default always LEGACY."""
        if not self.enabled and not self.shadow:
            return MODE_LEGACY
        if self.shadow:
            return MODE_SHADOW
        if self.enabled and self.safe_pilot and self.is_pilot_domain(domain):
            return MODE_PILOT
        if self.enabled and not self.safe_pilot:
            # Without the safe-pilot gate, the domain is not authorized: any
            # unverified consolidation is refused.
            return MODE_BLOCK if domain else MODE_LEGACY
        return MODE_LEGACY

    def consolidation_allowed(self, domain: str = "") -> bool:
        """Whether the current mode permits verified consolidation."""
        mode = self.mode_for(domain)
        if mode in (MODE_PILOT,):
            return True
        if mode == MODE_BLOCK:
            return False
        return True  # legacy/shadow do not alter existing behaviour
