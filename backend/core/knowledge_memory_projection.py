"""KNOWLEDGE → EVOLUTIONARY MEMORY projection read-model.

FASE: KNOWLEDGE → EVOLUTIONARY MEMORY → EXECUTABLE SELF-CORRECTION.

This module implements the projection bridge validated by
``KNOWLEDGE_TO_MEMORY_BRIDGE_AUDIT.md``: real knowledge consolidated by the
Knowledge Acquisition Engine (KAE, the ONLY knowledge authority) is mirrored
into EvolutionaryMemory as a DERIVED, PERSISTENT read-model, so that the
reasoning path (``_run_memory_retrieval`` → ``MEMORY_DEDUCTION``) can consume
it.

Guarantees:

  * KAE / Knowledge Graph remains the sole authority: this module NEVER writes
    to the Knowledge Graph and NEVER creates new knowledge. It only receives
    real validated facts through the public KAE hook API
    (``KnowledgeAcquisitionEngine.register_knowledge_hook``).
  * EvolutionaryMemory stays a projection/read-model derived from the KAE
    chain, not a second authority.
  * Every KnowledgeItem is built ONLY from real payload fields
    (subject/predicate/object/confidence/source/edge_id/candidate_id).
    No synthetic confidence, no fabricated evidence, no artificial events.
  * Idempotent: the same real fact (edge_id/candidate_id) projected twice
    produces a single logical memory item. The identity check survives
    restarts by scanning the persisted memory for the same real identifiers.
  * Persistence uses the existing EvolutionaryMemory mechanism
    (``store_experience_raw``), which round-trips through state.json.
"""
from __future__ import annotations

import hashlib
import logging
import time
from typing import Any, Dict, List, Set

from core.error_handling import log_silent_error
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem, KnowledgeStatus
from core.utils import safe_confidence

log = logging.getLogger("aeon")


class KnowledgeMemoryProjection:
    """Derives EvolutionaryMemory items from real KAE-validated facts.

    Registered in ``state_manager`` as an additive knowledge hook: for each
    real validated fact the KAE consolidates, one logical KnowledgeItem is
    written into EvolutionaryMemory via ``store_experience_raw``.
    """

    def __init__(self, memory: EvolutionaryMemory, embed_fn=None) -> None:
        self._memory = memory
        self._embed_fn = embed_fn or (lambda x: None)
        self._projected_ids: Set[str] = set()

    # ── public hook (registered on the KAE) ────────────────────────────────

    def on_knowledge_validated(self, payload: Dict[str, Any]) -> None:
        """KAE knowledge hook: mirror one real validated fact into memory.

        Payload (from ``KAE._notify_knowledge_validated``):
        subject, predicate, object, confidence, source, edge_id, candidate_id.

        Fully guarded: any failure is swallowed and never affects the
        acquisition pipeline (same contract as ``network_evolution`` hook).
        """
        try:
            subject = str(payload.get("subject") or "").strip()
            predicate = str(payload.get("predicate") or "").strip()
            object_ = str(payload.get("object") or "").strip()
            if not subject or not predicate or not object_:
                return

            edge_id = payload.get("edge_id")
            candidate_id = payload.get("candidate_id")
            identity = str(edge_id or candidate_id or "").strip()

            if self._memory is None:
                return
            if self._already_projected(identity, subject, predicate, object_):
                return

            content = f"{subject} {predicate} {object_}"
            embedding = self._embed(content)
            if embedding is None:
                return

            item = KnowledgeItem(
                id=self._item_id(identity, content),
                content=content,
                embedding=embedding,
                confidence=safe_confidence(payload.get("confidence"), 0.0),
                creation_time=time.time(),
                last_access=time.time(),
                access_count=1,
                source=str(payload.get("source") or "knowledge_consolidation"),
                verified=True,
                related_ids=self._related_ids(edge_id, candidate_id),
                status=KnowledgeStatus.CONFIRMED,
                knowledge_state="validated",
                entity_type="fact",
            )
            # Chain evidence read by EvolutionaryMemoryRouter._item_evidence:
            # real, derived from the KAE-validated consolidation. These drive
            # the promotion decision at write time (not persisted).
            item.candidate_id = str(candidate_id) if candidate_id else None
            item.validation_source = "validated"
            item.provenance = {
                "source": item.source,
                "edge_id": edge_id,
                "candidate_id": candidate_id,
            }
            item.kg_verified = True
            item.knowledge_state_updated = True
            item.kae_consolidation = True

            self._memory.store_experience_raw(item)
            if identity:
                self._projected_ids.add(identity)
        except Exception as exc:
            log_silent_error("knowledge_memory_projection", "internal", exc=exc)

    # ── idempotency (survives restart) ─────────────────────────────────────

    def _already_projected(self, identity: str, subject: str, predicate: str, object_: str) -> bool:
        if identity and identity in self._projected_ids:
            return True
        if self._memory is None:
            return False
        content = f"{subject} {predicate} {object_}"
        for item in self._memory.get_all():
            ids = getattr(item, "related_ids", None) or []
            if identity and identity in ids:
                return True
            if (item.content or "").strip() == content:
                return True
        return False

    # ── helpers ────────────────────────────────────────────────────────────

    def _embed(self, content: str) -> Any:
        if self._embed_fn is None:
            return None
        try:
            emb = self._embed_fn(content)
            if emb is None:
                return None
            return emb
        except Exception as exc:
            log_silent_error("knowledge_memory_projection", "embedding", exc=exc)
            return None

    @staticmethod
    def _related_ids(edge_id: Any, candidate_id: Any) -> List[str]:
        ids: List[str] = []
        for value in (edge_id, candidate_id):
            if value:
                ids.append(str(value))
        return ids

    @staticmethod
    def _item_id(identity: str, content: str) -> str:
        if identity:
            return f"kp_{identity}"
        return f"kp_{hashlib.md5(content.encode('utf-8', 'replace')).hexdigest()[:16]}"

    def resync(self) -> None:
        """Reconcile the in-memory idempotency cache with the real store.

        Called after external memory mutations (e.g. test teardowns that
        restore a snapshot) so the cache never diverges from the persisted
        projection: identities of items no longer present are forgotten,
        identities of items still present are kept.
        """
        present: Set[str] = set()
        if self._memory is not None:
            for item in self._memory.get_all():
                if getattr(item, "knowledge_state", "") != "validated":
                    continue
                for rid in (getattr(item, "related_ids", None) or []):
                    if rid:
                        present.add(str(rid))
        self._projected_ids = present

    # ── observability ──────────────────────────────────────────────────────

    def stats(self) -> Dict[str, Any]:
        memory_items = 0
        projected = 0
        if self._memory is not None:
            for item in self._memory.get_all():
                memory_items += 1
                if getattr(item, "knowledge_state", "") == "validated":
                    projected += 1
        return {
            "projected_identities": sorted(self._projected_ids),
            "memory_items": memory_items,
            "projected_items": projected,
        }
