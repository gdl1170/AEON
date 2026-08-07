"""FASE 5.4 — Controlled Knowledge Pipeline activation (gradual migration).

This module is strictly additive and reversible. It introduces a rollout
config and a shadow runner so the new Knowledge Pipeline can be measured and
activated gradually without any global switch:

  * :class:`KnowledgePipelineRolloutConfig` — enabled flag, rollout %, source
    tracking, pilot domains (all OFF / 0% / empty by default);
  * :func:`run_shadow_knowledge_pipeline`  — runs the knowledge chain in
    ISOLATION (fresh candidate store + fresh KG), returning
    :class:`ShadowKnowledgeResult`; zero production side effects;
  * :func:`rollout_mode` — resolves the active mode:
    ``legacy`` / ``shadow`` / ``pilot``.

Nothing here modifies the legacy pipeline, web_files, memory, or consumers.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# ── Modes ───────────────────────────────────────────────────────────────────
MODE_LEGACY = "legacy"
MODE_SHADOW = "shadow"
MODE_PILOT = "pilot"

# Source tracking keys (which path produced each piece of knowledge).
SOURCE_LEGACY_UPLOAD = "legacy_upload"
SOURCE_KNOWLEDGE_PIPELINE_UPLOAD = "knowledge_pipeline_upload"

# Environment flags.
ENV_ENABLED = "KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"
ENV_SHADOW = "KNOWLEDGE_PIPELINE_SHADOW"
ENV_ROLLOUT_PERCENT = "KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT"
ENV_PILOT_DOMAINS = "KNOWLEDGE_PIPELINE_PILOT_DOMAINS"

# Legacy flag default (unchanged).
FLAG_DEFAULT = False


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


@dataclass
class KnowledgePipelineRolloutConfig:
    """Rollout configuration for the Knowledge Pipeline (all OFF by default)."""

    enabled: bool = False
    rollout_percent: int = 0            # 0% = no real activation
    pilot_domains: List[str] = field(default_factory=list)
    shadow: bool = False
    source_tracking: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.source_tracking:
            self.source_tracking = {
                MODE_LEGACY: SOURCE_LEGACY_UPLOAD,
                MODE_PILOT: SOURCE_KNOWLEDGE_PIPELINE_UPLOAD,
                MODE_SHADOW: SOURCE_LEGACY_UPLOAD,  # shadow writes nothing real
            }

    @classmethod
    def from_env(cls) -> "KnowledgePipelineRolloutConfig":
        pilots = [
            d.strip() for d in os.environ.get(ENV_PILOT_DOMAINS, "").split(",")
            if d.strip()
        ]
        return cls(
            enabled=_env_bool(ENV_ENABLED, FLAG_DEFAULT),
            rollout_percent=_env_int(ENV_ROLLOUT_PERCENT, 0),
            pilot_domains=pilots,
            shadow=_env_bool(ENV_SHADOW, False),
        )

    def is_pilot_domain(self, domain: str) -> bool:
        return bool(domain) and domain in (self.pilot_domains or [])

    def mode_for(self, domain: str = "") -> str:
        """Resolve the active mode for a domain.

        * shadow  → run legacy + isolated knowledge chain (no writes);
        * enabled AND domain is a pilot domain → real knowledge pipeline;
        * otherwise → legacy (unchanged behaviour).
        """
        if self.shadow:
            return MODE_SHADOW
        if self.enabled and self.is_pilot_domain(domain):
            return MODE_PILOT
        return MODE_LEGACY

    def source_key_for(self, domain: str = "") -> str:
        mode = self.mode_for(domain)
        return self.source_tracking.get(mode, SOURCE_LEGACY_UPLOAD)


@dataclass
class ShadowKnowledgeResult:
    """Metrics from a shadow run. Does NOT touch KG/memory/response."""

    candidate_count: int = 0
    validated_count: int = 0
    validation_failures: int = 0
    provenance_count: int = 0
    concepts_extracted: int = 0
    entities_extracted: int = 0
    relations_extracted: int = 0
    timestamp: float = field(default_factory=time.time)
    source_key: str = SOURCE_LEGACY_UPLOAD
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_count": self.candidate_count,
            "validated_count": self.validated_count,
            "validation_failures": self.validation_failures,
            "provenance_count": self.provenance_count,
            "concepts_extracted": self.concepts_extracted,
            "entities_extracted": self.entities_extracted,
            "relations_extracted": self.relations_extracted,
            "timestamp": self.timestamp,
            "source_key": self.source_key,
            "error": self.error,
        }


def run_shadow_knowledge_pipeline(
    content: str,
    filename: str = "",
    config: Optional[KnowledgePipelineRolloutConfig] = None,
) -> ShadowKnowledgeResult:
    """Run the Knowledge Pipeline in ISOLATION and report metrics only.

    A fresh CandidateStore + fresh KnowledgeGraph are used, so:
      * no additional KG writes to the production graph;
      * no memory writes;
      * no user-visible response change.

    Only the ShadowKnowledgeResult is retained.
    """
    config = config or KnowledgePipelineRolloutConfig.from_env()
    result = ShadowKnowledgeResult(source_key=config.source_key_for())
    if not content or not content.strip():
        result.error = "empty_content"
        return result

    try:
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        from core.knowledge_extraction import (
            extract_knowledge,
            submit_extracted_knowledge,
        )

        # Isolated engine: nothing shared with the production graph/memory.
        isolated_kg = EnhancedKnowledgeGraph()
        isolated_kae = KnowledgeAcquisitionEngine(knowledge_graph=isolated_kg)

        extract_result = extract_knowledge(
            content, source=f"file:{filename}",
        )
        result.concepts_extracted = len(extract_result.concepts)
        result.entities_extracted = len(extract_result.entities)
        result.relations_extracted = len(extract_result.relations)

        submission = submit_extracted_knowledge(
            acquisition=isolated_kae,
            result=extract_result,
            source=f"file:{filename}",
            context=f"Shadow document: {filename}",
            # Mirror the real upload path (file_knowledge_pipeline) so the
            # shadow comparison is apples-to-apples.
            confidence_bonus=0.2,
        )
        result.candidate_count = submission.get("candidates_submitted", 0)
        result.provenance_count = len(submission.get("candidate_ids", []))

        # Run the ValidationPipeline on the isolated store (no KG writes to
        # production; the isolated graph absorbs the validated relations).
        for cid in submission.get("candidate_ids", []):
            try:
                state = isolated_kae.validate_candidate(cid)
                if state == "validated":
                    result.validated_count += 1
                else:
                    result.validation_failures += 1
            except Exception:
                result.validation_failures += 1

    except Exception as exc:  # shadow must never break the legacy upload
        log.debug("run_shadow_knowledge_pipeline failed: %s", exc, exc_info=True)
        result.error = str(exc)[:300]
    return result


def rollout_mode(domain: str = "") -> str:
    """Current rollout mode for a domain (legacy/shadow/pilot)."""
    return KnowledgePipelineRolloutConfig.from_env().mode_for(domain)
