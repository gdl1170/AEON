"""File Knowledge Router (FASE 5.11) — first real, flag-protected migration.

Single routing decision for the ``web_files`` upload path:

    KNOWLEDGE_PIPELINE_UPLOAD_ENABLED = false (default)
        → IDENTICAL legacy behaviour (document chunks → consolidated with
          verified=True, exactly as HEAD)

    KNOWLEDGE_PIPELINE_UPLOAD_ENABLED = true
        → document → FileKnowledgeRouter → process_file_into_knowledge()
          → CandidateStore → ValidationPipeline → VALIDATED → KAE
          → KG verified → KnowledgeState
        → chunks are stored ONLY in memory.ephemeral (or become candidates);
          they are NEVER written to memory.consolidated before validation.

Guarantees of this module:

  * additive and reversible — default is OFF (legacy);
  * it never modifies CandidateStore / ValidationPipeline / KnowledgeState /
    KAE / persistence / JSON schema;
  * the chunk store policy is the ONLY behaviour it changes when enabled.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, Optional

import numpy as np

log = logging.getLogger("aeon")

# Feature flag (default OFF → legacy behaviour).
ENV_UPLOAD = "KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"

MODE_LEGACY = "legacy"
MODE_KNOWLEDGE = "knowledge"

STORAGE_EPHEMERAL = "ephemeral"
STORAGE_CONSOLIDATED = "consolidated"

# Same fixed confidence the legacy upload path used for every chunk.
LEGACY_CHUNK_CONFIDENCE = 0.8


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def is_upload_pipeline_enabled() -> bool:
    """Read the current feature flag. Default is OFF (legacy)."""
    return _env_bool(ENV_UPLOAD)


class FileKnowledgeRouter:
    """Routes a document upload to the legacy or the knowledge path.

    The router is the ONLY decision point for this migration. It is
    re-instantiated per upload so toggling the flag takes effect on the next
    request (immediate rollback, no restart required).
    """

    def __init__(self, enabled: Optional[bool] = None) -> None:
        self._enabled = is_upload_pipeline_enabled() if enabled is None else bool(enabled)

    def is_enabled(self) -> bool:
        return self._enabled

    def mode(self) -> str:
        return MODE_KNOWLEDGE if self._enabled else MODE_LEGACY

    def consolidation_allowed(self) -> bool:
        """True only in legacy mode.

        In the knowledge path a chunk is never written to consolidated before
        validation — it goes to ephemeral (or becomes a candidate).
        """
        return not self._enabled

    def chunk_storage(self) -> str:
        return STORAGE_CONSOLIDATED if not self._enabled else STORAGE_EPHEMERAL

    def store_chunk(
        self,
        *,
        chunk: str,
        embedding: np.ndarray,
        memory: Any,
        filename: str,
    ) -> Any:
        """Store one document chunk according to the current mode.

        Legacy (OFF): identical to HEAD — item with confidence 0.8 and
        verified=True added to memory.consolidated.

        Knowledge (ON): verified=False and added to memory.ephemeral only.
        """
        from core.evolutionary_memory import KnowledgeItem

        verified = self.consolidation_allowed()
        item = KnowledgeItem(
            id=f"file_{int(time.time() * 1000)}_{np.random.randint(0, 9999)}",
            content=chunk,
            embedding=embedding,
            confidence=LEGACY_CHUNK_CONFIDENCE,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source=f"file:{filename}",
            verified=verified,
        )
        if verified:
            memory.consolidated.add(item)
        else:
            memory.ephemeral.add(item)
        return item

    def run_knowledge_pipeline(
        self,
        *,
        content: str,
        filename: str,
        provenance_registry: Any,
        acquisition: Any,
    ) -> Dict[str, Any]:
        """Route the document through the canonical knowledge chain.

        ``process_file_into_knowledge`` submits extracted relations as
        candidates (CandidateStore) and validates them through the
        ValidationPipeline; validated candidates are consolidated into the KG
        by the KAE and reflected in KnowledgeState. Runs identically in both
        modes (it is the same call the legacy path already performs).
        """
        from core.file_knowledge_pipeline import process_file_into_knowledge

        return process_file_into_knowledge(
            content=content,
            filename=filename,
            provenance_registry=provenance_registry,
            acquisition=acquisition,
            submit_candidates=True,
        )
