"""FASE 5.2 — Convergence adapters (additive, reversible, no API changes).

This module isolates every FASE 5.2 change so the legacy File Upload pipeline
and the FASE-5 Knowledge Pipeline can converge without a global refactor:

  * :class:`KnowledgeMemoryLevel`        — 5.2.B classification adapter
  * :func:`classify_memory_level`        — memory store -> level mapping
  * :class:`FileKnowledgeRouter`         — 5.2.C feature-flag pipeline router
  * :func:`revalidate_historical_candidates` — 5.2.E safe historical
    re-validation (never resets data, never overwrites history)

Nothing here changes persisted formats, public APIs, or the Knowledge Graph.
"""
from __future__ import annotations

import logging
import os
import time
from enum import Enum
from typing import Any, Dict, List, Optional

from core.candidate_knowledge import (
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)

log = logging.getLogger("aeon")

# ── 5.2.C feature flag ──────────────────────────────────────────────────────
FEATURE_FLAG = "KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"

LEGACY_UPLOAD_PIPELINE = "legacy_upload_pipeline"
KNOWLEDGE_PIPELINE = "knowledge_pipeline"


def feature_flag_enabled() -> bool:
    """Feature flag controlling upload pipeline routing.

    Default is *off*: behaviour is identical to the current legacy upload
    pipeline. Turning it on routes uploads through the FASE-5 chain
    (Extraction → CandidateStore → ValidationPipeline → KAE → KG).
    """
    raw = os.environ.get(FEATURE_FLAG, "false").strip().lower()
    return raw in ("1", "true", "yes", "on")


# ── 5.2.B Memory classification adapter ────────────────────────────────────
class KnowledgeMemoryLevel(str, Enum):
    """Level classification of memory entries (read-only adapter).

    Introduced in FASE 5.2 to label *why* an entry sits in memory without
    touching the memory store API. ``memory`` may contain familiarity;
    ``KnowledgeState.consolidation`` only comes from the validated chain.
    """

    OBSERVED = "observed"       # weak single observation (familiarity)
    LEARNED = "learned"         # repeated exposure, higher confidence
    ACQUIRED = "acquired"       # candidate submitted, not yet validated
    VALIDATED = "validated"     # candidate validated + KG verified


def classify_memory_level(
    confidence: float,
    verified: bool = False,
    candidate_state: Optional[str] = None,
    kg_verified: bool = False,
) -> KnowledgeMemoryLevel:
    """Map memory/candidate signals to a :class:`KnowledgeMemoryLevel`.

    A pure adapter — it never writes anything, so the memory store API and
    persisted formats stay untouched.

    Order of precedence:
      1. candidate validated AND kg_verified → VALIDATED
      2. candidate pending/active               → ACQUIRED
      3. verified + high confidence             → LEARNED
      4. everything else                        → OBSERVED
    """
    if candidate_state == STATE_VALIDATED and kg_verified:
        return KnowledgeMemoryLevel.VALIDATED
    if candidate_state in (STATE_PENDING, "conflicting"):
        return KnowledgeMemoryLevel.ACQUIRED
    if verified and confidence >= 0.6:
        return KnowledgeMemoryLevel.LEARNED
    return KnowledgeMemoryLevel.OBSERVED


# ── 5.2.C Pipeline router ───────────────────────────────────────────────────
class FileKnowledgeRouter:
    """Routes uploaded files to the configured knowledge pipeline.

    When the feature flag is off (default) the legacy upload pipeline is
    used unchanged. When on, files are routed through the FASE-5 knowledge
    pipeline (extract → candidates → validation → KAE → KG).
    """

    def __init__(self, flag: Optional[str] = None) -> None:
        self._flag_override = flag

    def mode(self) -> str:
        if self._flag_override is not None:
            enabled = self._flag_override.strip().lower() in ("1", "true", "yes", "on")
        else:
            enabled = feature_flag_enabled()
        return KNOWLEDGE_PIPELINE if enabled else LEGACY_UPLOAD_PIPELINE

    def process(
        self,
        content: str,
        filename: str,
        acquisition: Any = None,
        provenance_registry: Any = None,
    ) -> Dict[str, Any]:
        mode = self.mode()
        if mode == KNOWLEDGE_PIPELINE:
            return self._run_knowledge_pipeline(
                content, filename, acquisition, provenance_registry,
            )
        return self._run_legacy_pipeline(
            content, filename, acquisition, provenance_registry,
        )

    def _run_knowledge_pipeline(
        self,
        content: str,
        filename: str,
        acquisition: Any = None,
        provenance_registry: Any = None,
    ) -> Dict[str, Any]:
        from core.file_knowledge_pipeline import process_file_into_knowledge
        return process_file_into_knowledge(
            content=content,
            filename=filename,
            provenance_registry=provenance_registry,
            acquisition=acquisition,
            submit_candidates=True,
        )

    def _run_legacy_pipeline(
        self,
        content: str,
        filename: str,
        acquisition: Any = None,
        provenance_registry: Any = None,
    ) -> Dict[str, Any]:
        # Legacy path: extraction + provenance only. NO candidate chain and NO
        # KG writes, matching today's behaviour where the primary upload path
        # feeds memory directly without reaching CandidateStore/Validation.
        from core.file_knowledge_pipeline import process_file_into_knowledge
        return process_file_into_knowledge(
            content=content,
            filename=filename,
            provenance_registry=provenance_registry,
            acquisition=acquisition,
            submit_candidates=False,
        )


# ── 5.2.E Historical candidate re-validation ───────────────────────────────
# A validation run is an ordered history entry appended to a candidate.
# Re-validation never mutates prior history: it only appends new runs.
def _append_validation_run(
    candidate: CandidateKnowledge,
    outcome: str,
    reason: str,
    validated_confidence: float = 0.0,
) -> None:
    candidate.validation_history.append({
        "ts": time.time(),
        "outcome": outcome,
        "reason": reason,
        "confidence": round(validated_confidence, 3),
    })


def revalidate_historical_candidates(
    store: CandidateKnowledgeStore,
    *,
    source_reliability_min: float = 0.9,
    revalidation_engine: Any = None,
    limit: int = 200,
) -> Dict[str, Any]:
    """Re-examine historical candidates without resetting anything.

    Rules (FASE 5.2.E):
      * only candidates with valid provenance AND reliable source are touched;
      * previous history is preserved — every pass appends a new run;
      * state only moves rejected→validated when a *new* validation run
        (through the KAE) passes; otherwise nothing is overwritten.

    ``revalidation_engine`` may be any object exposing
    ``validate_candidate(candidate_id) -> str`` (typically the KAE). If
    provided, eligible rejected candidates are re-validated through the real
    pipeline. If omitted, this becomes a pure audit pass (history append only).
    """
    report: Dict[str, Any] = {
        "eligible": 0,
        "skipped_unprovenanced": 0,
        "skipped_low_reliability": 0,
        "revalidated": 0,
        "promoted_to_validated": 0,
        "scanned": store.total(),
        "scanned_at": time.time(),
    }
    for candidate in list(getattr(store, "_candidates", {}).values()):
        # Eligibility: valid provenance + reliable source.
        prov = getattr(candidate, "provenance", None) or []
        if not prov:
            report["skipped_unprovenanced"] += 1
            continue
        if candidate.source_reliability < source_reliability_min:
            report["skipped_low_reliability"] += 1
            continue
        report["eligible"] += 1
        _append_validation_run(
            candidate,
            outcome="rechecked",
            reason="historical re-validation pass (FASE 5.2.E)",
        )
        if revalidation_engine is not None and candidate.state == STATE_REJECTED:
            try:
                new_state = revalidation_engine.validate_candidate(candidate.id)
            except Exception:
                log.debug("revalidate_historical_candidates: revalidate failed "
                          "for %s", candidate.id, exc_info=True)
                new_state = candidate.state
            if new_state == STATE_VALIDATED:
                report["promoted_to_validated"] += 1
            report["revalidated"] += 1
    return report
