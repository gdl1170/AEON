"""FASE 5.12 — Cognitive Memory Controller Migration router.

Decide il percorso di scrittura in ``memory.consolidated`` proveniente dal
``CognitiveMemoryController.store``:

    KNOWLEDGE_PIPELINE_MEMORY_ENABLED = false (default)
        → IDENTICAL legacy behaviour (confidence > 0.6 → consolidated,
          verified = confidence > 0.7)

    KNOWLEDGE_PIPELINE_MEMORY_ENABLED = true
        → nessuna promozione diretta a consolidated: la memoria consolidata
          può ricevere elementi SOLO se la catena verificata è completa:

            KnowledgeItem → Candidate → CandidateStore → ValidationPipeline
            → VALIDATED → KAE → KnowledgeState → memory.consolidated

Il router è l'unico punto di decisione della migrazione. Quando il gate è
bloccato l'elemento degrada in sicurezza su ``memory.ephemeral`` (mai
scartato, mai consolidato) con un ``block_reason`` esplicativo.

Garanzie di questo modulo:

  * additivo e reversibile — default OFF (legacy byte-identico);
  * non modifica CandidateStore / ValidationPipeline / KAE / KnowledgeState /
    schema persistente / persistence;
  * non solleva mai eccezioni sulla via di storage (degradation-safe):
    CandidateStore non disponibile, ValidationPipeline in errore, KAE non
    disponibile, timeout, input incompleto → gate bloccato → ephemeral.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# Feature flag (default OFF → legacy behaviour).
ENV_MEMORY = "KNOWLEDGE_PIPELINE_MEMORY_ENABLED"

MODE_LEGACY = "legacy"
MODE_KNOWLEDGE = "knowledge"

# Stato di validazione richiesto dalla catena (KnowledgeStatus.VALIDATED).
VALIDATED_STATUS = "validated"

# Soglie legacy, identiche al comportamento attuale del controller.
LEGACY_CONSOLIDATION_THRESHOLD = 0.6
LEGACY_VERIFIED_THRESHOLD = 0.7


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def is_memory_pipeline_enabled() -> bool:
    """Read the current feature flag. Default is OFF (legacy)."""
    return _env_bool(ENV_MEMORY)


@dataclass(frozen=True)
class ConsolidationDecision:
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


class CognitiveMemoryRouter:
    """Decide il percorso di scrittura della memoria consolidata.

    Istanziazione per-uso (il flag viene riletto da env), così l'attivazione /
    rollback è immediata senza riavvio.
    """

    def __init__(self, enabled: Optional[bool] = None) -> None:
        self._enabled = is_memory_pipeline_enabled() if enabled is None else bool(enabled)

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
    ) -> ConsolidationDecision:
        """Gate: la consolidazione è permessa solo con catena completa.

        OFF → sempre permessa (legacy). ON → richiesti candidate_id,
        ValidationResult VALIDATED, provenance, KG verification e
        KnowledgeState update. ``confidence`` è accettata per compatibilità ma
        non può MAI da sola sbloccare la consolidazione nel percorso KNOWLEDGE.
        """
        if not self._enabled:
            return ConsolidationDecision(allowed=True, block_reason="", mode=MODE_LEGACY)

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
            return ConsolidationDecision(
                allowed=False, block_reason="; ".join(reasons), mode=MODE_KNOWLEDGE
            )
        return ConsolidationDecision(allowed=True, block_reason="", mode=MODE_KNOWLEDGE)

    def store_item(
        self,
        *,
        memory: Any,
        item: Any,
        confidence: float = 0.0,
        **evidence: Any,
    ) -> Dict[str, Any]:
        """Stora l'elemento secondo la modalità corrente (degradation-safe).

        LEGACY: byte-identico all'attuale
        ``consolidated.add(item) if confidence > 0.6 else ephemeral.add(item)``.

        KNOWLEDGE: consolida solo con catena completa; altrimenti l'elemento
        va su ephemeral con ``allowed=False`` e ``block_reason`` esplicativo.
        Non solleva mai eccezioni.
        """
        try:
            if not self._enabled:
                if confidence > LEGACY_CONSOLIDATION_THRESHOLD:
                    memory.consolidated.add(item)
                    return {
                        "stored": True,
                        "target": "consolidated",
                        "allowed": True,
                        "block_reason": "",
                        "mode": MODE_LEGACY,
                    }
                memory.ephemeral.add(item)
                return {
                    "stored": True,
                    "target": "ephemeral",
                    "allowed": True,
                    "block_reason": "",
                    "mode": MODE_LEGACY,
                }

            decision = self.consolidation_allowed(confidence=confidence, **evidence)
            if decision.allowed:
                memory.consolidated.add(item)
                target = "consolidated"
            else:
                memory.ephemeral.add(item)
                target = "ephemeral"
            return {
                "stored": True,
                "target": target,
                "allowed": decision.allowed,
                "block_reason": decision.block_reason,
                "mode": MODE_KNOWLEDGE,
            }
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("CognitiveMemoryRouter.store_item degraded: %s", exc)
            return {
                "stored": False,
                "target": "none",
                "allowed": False,
                "block_reason": f"storage_error:{exc}",
                "mode": MODE_KNOWLEDGE if self._enabled else MODE_LEGACY,
            }
