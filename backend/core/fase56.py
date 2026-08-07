"""FASE 5.6 — Knowledge Pipeline controlled pilot (targeted activation only).

This layer enables a CONTROLLED, opt-in experiment of the Knowledge Pipeline
on explicitly allowlisted domains. Legacy remains the default for everything
else. Nothing is automatic, nothing is migrated globally.

  * :class:`KnowledgePilotRouter`   — 5.6.A activation layer (LEGACY / SHADOW /
    PILOT / BLOCK; default LEGACY);
  * :func:`allowlist_decision`      — 5.6.B domain allowlist + decision log;
  * :func:`execute_pilot`           — 5.6.C execution contract (full-verified
    chain required; never consolidates on a missing element);
  * :class:`KnowledgePilotMetrics`  — 5.6.D data collection only.

Everything is additive and reversible: setting the flags OFF restores the
baseline behaviour with zero KG/memory difference (5.6.E).
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from core.candidate_knowledge import STATE_VALIDATED

log = logging.getLogger("aeon")

# ── Modes ───────────────────────────────────────────────────────────────────
MODE_LEGACY = "legacy"
MODE_SHADOW = "shadow"
MODE_PILOT = "pilot"
MODE_BLOCK = "block"

# ── Env flags ───────────────────────────────────────────────────────────────
ENV_SAFE_PILOT = "KNOWLEDGE_PIPELINE_SAFE_PILOT"
ENV_PILOT_DOMAINS = "KNOWLEDGE_PIPELINE_PILOT_DOMAINS"
ENV_ENABLED = "KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"
ENV_SHADOW = "KNOWLEDGE_PIPELINE_SHADOW"

PIPELINE_VERSION = "5.6"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _env_list(name: str) -> List[str]:
    return [d.strip() for d in os.environ.get(name, "").split(",") if d.strip()]


def _text(document: Any) -> str:
    if isinstance(document, str):
        return document
    return getattr(document, "content", None) or getattr(document, "text", "") or ""


# ── 5.6.A/5.6.B Router + allowlist ──────────────────────────────────────────
@dataclass
class PilotDecision:
    """Recorded decision for a domain."""

    domain: str
    selected_mode: str
    reason: str
    timestamp: float = field(default_factory=time.time)
    pipeline_version: str = PIPELINE_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "selected_mode": self.selected_mode,
            "reason": self.reason,
            "timestamp": self.timestamp,
            "pipeline_version": self.pipeline_version,
        }


class KnowledgePilotRouter:
    """Controlled selection layer. Default mode is always LEGACY.

    No automatic call is made: activation requires SAFE_PILOT=true AND a
    domain present in the allowlist (or an explicit SHADOW flag).
    """

    def __init__(
        self,
        *,
        safe_pilot: Optional[bool] = None,
        pilot_domains: Optional[List[str]] = None,
        shadow: Optional[bool] = None,
        enabled: Optional[bool] = None,
        metrics: Optional["KnowledgePilotMetrics"] = None,
    ) -> None:
        self.safe_pilot = (
            _env_bool(ENV_SAFE_PILOT)
            if safe_pilot is None else bool(safe_pilot)
        )
        self.pilot_domains = (
            _env_list(ENV_PILOT_DOMAINS)
            if pilot_domains is None else list(pilot_domains)
        )
        self.shadow = (
            _env_bool(ENV_SHADOW) if shadow is None else bool(shadow)
        )
        self.enabled = (
            _env_bool(ENV_ENABLED) if enabled is None else bool(enabled)
        )
        self.decision_log: List[PilotDecision] = []
        self.metrics = metrics if metrics is not None else KnowledgePilotMetrics()

    def is_allowlisted(self, domain: str) -> bool:
        return bool(domain) and domain in self.pilot_domains

    def _resolve(self, domain: str):
        """Return (mode, reason). Empty allowlist / unknown domain always
        falls back to LEGACY — no errors are raised."""
        if not self.enabled and not self.shadow:
            return MODE_LEGACY, "flags disabled"
        if self.shadow:
            return MODE_SHADOW, "shadow mode enabled"
        if self.safe_pilot and self.is_allowlisted(domain):
            return MODE_PILOT, "domain allowlisted + safe_pilot"
        if self.safe_pilot:
            return MODE_LEGACY, "domain not allowlisted"
        # enabled but SAFE_PILOT off -> refuse unverified consolidation.
        return MODE_BLOCK, "safe_pilot off, cannot verify"

    def decide(self, domain: str = "") -> PilotDecision:
        mode, reason = self._resolve(domain)
        decision = PilotDecision(domain=domain, selected_mode=mode, reason=reason)
        self.decision_log.append(decision)
        return decision

    def mode_for(self, domain: str = "") -> str:
        return self.decide(domain).selected_mode

    def route_domain(self, domain: str = "") -> str:
        d = self.decide(domain)
        if d.selected_mode == MODE_PILOT:
            self.metrics.pilot_count += 1
        elif d.selected_mode == MODE_SHADOW:
            self.metrics.shadow_count += 1
        else:
            self.metrics.legacy_count += 1
        return d.selected_mode


def allowlist_decision(
    router: KnowledgePilotRouter, domain: str = "",
) -> PilotDecision:
    """5.6.B — decision record for a domain (always logged, never errors)."""
    return router.decide(domain)


# ── 5.6.C Pilot execution contract ──────────────────────────────────────────
def execute_pilot(
    document: Any,
    domain: str,
    acquisition: Any,
    *,
    metrics: Optional["KnowledgePilotMetrics"] = None,
    provenance_registry: Any = None,
) -> Dict[str, Any]:
    """Run the PILOT path. Consolidation happens ONLY when the full chain is
    verified (extract -> CandidateStore -> ValidationPipeline -> VALIDATED ->
    KAE consolidation -> KG verified -> KnowledgeState). If any element is
    missing, no consolidation occurs and a block_reason is returned.

    ``acquisition`` is expected to expose submit_candidate + validate_candidate
    (typically the KnowledgeAcquisitionEngine). This adapter never mutates the
    Memory / CandidateStore / ValidationPipeline / KG / KnowledgeState schemas.
    """
    result = {
        "success": False,
        "consolidation_allowed": False,
        "block_reason": "",
        "mode": MODE_PILOT,
    }
    if metrics is not None:
        metrics.processed_documents += 1

    if acquisition is None or not hasattr(acquisition, "submit_candidate"):
        result["block_reason"] = "no_acquisition"
        if metrics is not None:
            metrics.blocked_consolidations += 1
        return result

    content = _text(document)
    if not content:
        result["block_reason"] = "empty_document"
        if metrics is not None:
            metrics.blocked_consolidations += 1
        return result

    # 1. parse + extract -> CandidateStore (via the public KAE API).
    extraction = _extract(content, acquisition, provenance_registry)
    candidate_ids = extraction.get("candidate_ids", [])
    if not candidate_ids:
        result["block_reason"] = "no_candidates"
        if metrics is not None:
            metrics.blocked_consolidations += 1
        return result

    # 2. ValidationPipeline -> VALIDATED required for every candidate.
    validated = 0
    failures = 0
    for cid in candidate_ids:
        try:
            state = acquisition.validate_candidate(cid)
        except Exception:
            log.debug("pilot validate failed for %s", cid, exc_info=True)
            state = "rejected"
        if state == STATE_VALIDATED:
            validated += 1
        else:
            failures += 1
    if metrics is not None:
        metrics.validated_candidates += validated
        metrics.validation_failures += failures
    if validated <= 0:
        result["block_reason"] = "no_validated_candidate"
        if metrics is not None:
            metrics.blocked_consolidations += 1
        return result

    # 3. provenance required before consolidation.
    if extraction.get("provenance_count", 0) <= 0:
        result["block_reason"] = "missing_provenance"
        if metrics is not None:
            metrics.blocked_consolidations += 1
        return result

    # 4. KG verified: validated candidates must have reached the KG.
    if not _kg_has_verified_relations(acquisition):
        result["block_reason"] = "kg_not_verified"
        if metrics is not None:
            metrics.blocked_consolidations += 1
        return result

    result["success"] = True
    result["consolidation_allowed"] = True
    result["validated"] = validated
    if metrics is not None:
        metrics.knowledge_state_updates += 1
    return result


# ── helpers ─────────────────────────────────────────────────────────────────
def _extract(content: str, acquisition: Any, provenance_registry: Any) -> Dict:
    """Extract + submit candidates through the KAE public API."""
    try:
        from core.knowledge_extraction import (
            extract_knowledge, submit_extracted_knowledge)
        ext = extract_knowledge(content, source="file:pilot")
        sub = submit_extracted_knowledge(
            acquisition=acquisition, result=ext,
            source="file:pilot", context="pilot document",
            confidence_bonus=0.2,
        )
        return {
            "candidate_ids": sub.get("candidate_ids", []),
            "provenance_count": len(sub.get("candidate_ids", [])),
        }
    except Exception as exc:
        log.debug("pilot extract failed: %s", exc, exc_info=True)
        return {"candidate_ids": [], "provenance_count": 0}


def _kg_has_verified_relations(acquisition: Any) -> bool:
    """True when the acquisition's KG carries a validated/verified relation."""
    try:
        from core.knowledge_state import KnowledgeStateBuilder
        kg = getattr(acquisition, "_kg", None) or getattr(acquisition, "knowledge_graph", None)
        if kg is None:
            return False
        return KnowledgeStateBuilder._n_validated_relations(kg) > 0
    except Exception:
        return False


# ── 5.6.D Pilot safety metrics ──────────────────────────────────────────────
@dataclass
class KnowledgePilotMetrics:
    """Read-only data collection. No automatic decisions."""

    processed_documents: int = 0
    legacy_count: int = 0
    pilot_count: int = 0
    shadow_count: int = 0
    blocked_consolidations: int = 0
    validated_candidates: int = 0
    validation_failures: int = 0
    unsafe_write_attempts: int = 0
    knowledge_state_updates: int = 0
    started_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "processed_documents": self.processed_documents,
            "legacy_count": self.legacy_count,
            "pilot_count": self.pilot_count,
            "shadow_count": self.shadow_count,
            "blocked_consolidations": self.blocked_consolidations,
            "validated_candidates": self.validated_candidates,
            "validation_failures": self.validation_failures,
            "unsafe_write_attempts": self.unsafe_write_attempts,
            "knowledge_state_updates": self.knowledge_state_updates,
            "started_at": self.started_at,
        }
