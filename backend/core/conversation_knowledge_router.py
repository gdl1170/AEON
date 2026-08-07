"""FASE 5.13 — Conversation Learning Migration router.

Decide il percorso di scrittura in ``memory.consolidated`` proveniente dal
``ConversationLearningEngine.consolidate_knowledge``:

    KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED = false (default)
        → IDENTICAL legacy behaviour (every extracted knowledge item with an
          embedding is written to consolidated exactly as HEAD)

    KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED = true
        → nessuna promozione diretta a consolidated: la conversazione diventa
          conoscenza consolidata SOLO se la catena verificata è completa:

            conversation input → knowledge candidate → CandidateStore
            → ValidationPipeline → VALIDATED → KnowledgeAcquisitionEngine
            → KG verified → KnowledgeState → memory.consolidated

Il router è l'unico punto di decisione della migrazione. Quando il gate è
bloccato l'elemento non viene consolidato (mai scartato, mai promosso) con un
``block_reason`` esplicativo.

Garanzie di questo modulo:

  * additivo e reversibile — default OFF (legacy byte-identico);
  * non modifica CandidateStore / ValidationPipeline / KAE / KnowledgeState /
    schema persistente / persistence;
  * non solleva mai eccezioni sulla via di storage (degradation-safe):
    CandidateStore non disponibile, ValidationPipeline in errore, KAE non
    disponibile, timeout, input incompleto → gate bloccato → non consolidato.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# Feature flag (default OFF → legacy behaviour).
ENV_CONVERSATION = "KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED"

MODE_LEGACY = "legacy"
MODE_KNOWLEDGE = "knowledge"

# Stato di validazione richiesto dalla catena (KnowledgeStatus.VALIDATED).
VALIDATED_STATUS = "validated"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def is_conversation_pipeline_enabled() -> bool:
    """Read the current feature flag. Default is OFF (legacy)."""
    return _env_bool(ENV_CONVERSATION)


@dataclass(frozen=True)
class ConversationConsolidationDecision:
    """Esito del gate di consolidamento.

    ``allowed=False`` con ``block_reason`` esplicativo quando la catena
    verificata non è completa.
    """

    allowed: bool
    block_reason: str
    mode: str


def _normalized_validation_status(validation_result: Any, validation_status: Optional[str]) -> str:
    if validation_status:
        return str(validation_status).strip().lower()
    if validation_result is not None:
        status = getattr(validation_result, "status", "") or ""
        return str(status).strip().lower()
    return ""


class ConversationKnowledgeRouter:
    """Decide il percorso di scrittura della memoria consolidata per la
    conversazione.

    Istanziazione per-uso (il flag viene riletto da env), così l'attivazione /
    rollback è immediata senza riavvio.
    """

    def __init__(self, enabled: Optional[bool] = None) -> None:
        self._enabled = is_conversation_pipeline_enabled() if enabled is None else bool(enabled)

    def is_enabled(self) -> bool:
        return self._enabled

    def mode(self) -> str:
        return MODE_KNOWLEDGE if self._enabled else MODE_LEGACY

    def consolidation_allowed(
        self,
        *,
        candidate_id: Any = None,
        validation_result: Any = None,
        validation_status: Optional[str] = None,
        provenance: Any = None,
        kg_verified: bool = False,
        knowledge_state_updated: bool = False,
        confidence: float = 0.0,
    ) -> ConversationConsolidationDecision:
        """Gate: la consolidazione è permessa solo con catena completa.

        OFF → sempre permessa (legacy). ON → richiesti candidate_id,
        ValidationResult VALIDATED, provenance, KG verification e
        KnowledgeState update. ``confidence`` è accettata per compatibilità ma
        non può MAI da sola sbloccare la consolidazione nel percorso KNOWLEDGE.
        """
        if not self._enabled:
            return ConversationConsolidationDecision(allowed=True, block_reason="", mode=MODE_LEGACY)

        reasons: List[str] = []
        if not candidate_id:
            reasons.append("missing_candidate")
        if not validation_result and not validation_status:
            reasons.append("missing_validation_result")
        status = _normalized_validation_status(validation_result, validation_status)
        if status != VALIDATED_STATUS:
            reasons.append("validation_status_not_validated")
        if not provenance:
            reasons.append("missing_provenance")
        if not kg_verified:
            reasons.append("missing_kg_verification")
        if not knowledge_state_updated:
            reasons.append("missing_knowledge_state_update")

        if reasons:
            return ConversationConsolidationDecision(
                allowed=False, block_reason="; ".join(reasons), mode=MODE_KNOWLEDGE
            )
        return ConversationConsolidationDecision(allowed=True, block_reason="", mode=MODE_KNOWLEDGE)

    def store_item(
        self,
        *,
        memory: Any,
        item: Any,
        **evidence: Any,
    ) -> Dict[str, Any]:
        """Stora l'elemento secondo la modalità corrente (degradation-safe).

        LEGACY: byte-identico all'attuale
        ``self.memory.consolidated.add(item)`` (nessuna soglia di confidenza:
        ogni knowledge item estratto con embedding viene consolidato).

        KNOWLEDGE: consolida solo con catena completa; altrimenti l'elemento
        non viene scritto su consolidated (allowed=False, block_reason
        esplicativo). Non solleva mai eccezioni.
        """
        try:
            if not self._enabled:
                memory.consolidated.add(item)
                return {
                    "stored": True,
                    "target": "consolidated",
                    "allowed": True,
                    "block_reason": "",
                    "mode": MODE_LEGACY,
                }

            decision = self.consolidation_allowed(**evidence)
            if decision.allowed:
                memory.consolidated.add(item)
                target = "consolidated"
            else:
                target = "blocked"
            return {
                "stored": True,
                "target": target,
                "allowed": decision.allowed,
                "block_reason": decision.block_reason,
                "mode": MODE_KNOWLEDGE,
            }
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("ConversationKnowledgeRouter.store_item degraded: %s", exc)
            return {
                "stored": False,
                "target": "blocked",
                "allowed": False,
                "block_reason": f"storage_error:{exc}",
                "mode": MODE_KNOWLEDGE if self._enabled else MODE_LEGACY,
            }
