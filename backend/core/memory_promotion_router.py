"""FASE 5.15 — Memory promotion authority router.

Single decision point for memory promotions that historically bypassed the
verified chain (``CognitiveMemoryController`` status / confidence promotions
and ``EvolutionaryMemory`` confidence-threshold / verified-flag / automatic
consolidations).

    KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED = false (default)
        → LEGACY: the promotion proceeds exactly as at HEAD (threshold-based
          confidence promotions, verified-flag promotions, automatic
          consolidations all unchanged).

    KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED = true
        → KNOWLEDGE: a promotion to consolidated / verified memory is executed
          only when the full verified chain is present:

            candidate id → ValidationPipeline VALIDATED → KAE consolidation →
            KG verified → KnowledgeState updated

        → without the chain the promotion is blocked (``allowed=False`` +
          ``block_reason``): never promoted, never lost, never deleted. The
          gate itself never raises.

The router is additive and reversible. It does not modify CandidateStore /
ValidationPipeline / KAE / KnowledgeState / persistence / schema, and it never
performs a promotion on the authority path unless the gate explicitly allows it.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from core.fase515 import (
    CLASS_AUTHENTICATED,
    CLASS_LEGACY_ALLOWED,
    CLASS_UNSAFE_PROMOTION,
    MemoryAuthorityAuditLog,
    MemoryAuthorityMetrics,
    classify_promotion_attempt,
)

log = logging.getLogger("aeon")

# Feature flag (default OFF → legacy behaviour).
ENV_PROMOTION = "KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED"

MODE_LEGACY = "legacy"
MODE_KNOWLEDGE = "knowledge"

# Stato di validazione richiesto dalla catena (KnowledgeStatus.VALIDATED).
VALIDATED_STATUS = "validated"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def is_memory_authority_enabled() -> bool:
    """Read the current feature flag. Default is OFF (legacy)."""
    return _env_bool(ENV_PROMOTION)


def _normalized_validation_status(validation_result: Any, validation_status: Optional[str]) -> str:
    if validation_status:
        return str(validation_status).strip().lower()
    if validation_result is not None:
        status = getattr(validation_result, "status", "") or ""
        return str(status).strip().lower()
    return ""


@dataclass(frozen=True)
class MemoryPromotionDecision:
    """Esito del gate di promozione della memoria.

    ``allowed=False`` con ``block_reason`` esplicativo quando la catena
    verificata non è completa.
    """

    allowed: bool
    block_reason: str
    mode: str
    classification: str


class MemoryPromotionRouter:
    """Decide se una promozione verso memoria consolidata / verificata è
    autorizzata. Istanziazione per-uso: il flag viene riletto da env, così
    attivazione / rollback sono immediati senza riavvio.
    """

    def __init__(
        self,
        enabled: Optional[bool] = None,
        metrics: Optional[MemoryAuthorityMetrics] = None,
        audit: Optional[MemoryAuthorityAuditLog] = None,
    ) -> None:
        self._enabled = is_memory_authority_enabled() if enabled is None else bool(enabled)
        self._metrics = metrics
        self._audit = audit
        self._gate_evidence: Dict[str, Any] = {}

    def is_enabled(self) -> bool:
        return self._enabled

    def mode(self) -> str:
        return MODE_KNOWLEDGE if self._enabled else MODE_LEGACY

    # ── evidence ─────────────────────────────────────────────────────────────
    def set_evidence(self, **evidence: Any) -> None:
        """Inietta l'evidenza della catena verificata per le promozioni."""
        self._gate_evidence = dict(evidence)

    def clear_evidence(self) -> None:
        self._gate_evidence = {}

    def gate_evidence(self) -> Dict[str, Any]:
        return dict(self._gate_evidence)

    # ── recording ────────────────────────────────────────────────────────────
    def _record(self, decision: MemoryPromotionDecision, component: str, operation: str) -> None:
        if self._metrics is not None:
            self._metrics.record_attempt(
                allowed=decision.allowed,
                legacy=(decision.mode == MODE_LEGACY),
                block_reason=decision.block_reason,
            )
        if self._audit is not None:
            self._audit.record(
                component=component or "unknown",
                operation=operation or "promotion",
                decision="allowed" if decision.allowed else "blocked",
                reason=decision.block_reason,
                mode=decision.mode,
                classification=decision.classification,
            )

    # ── gate ─────────────────────────────────────────────────────────────────
    def promotion_allowed(
        self,
        *,
        candidate_id: Any = None,
        validation_result: Any = None,
        validation_status: Optional[str] = None,
        kae_consolidation: bool = False,
        provenance: Any = None,
        kg_verified: bool = False,
        knowledge_state_updated: bool = False,
        confidence: float = 0.0,
        verified: bool = False,
        component: str = "",
        operation: str = "promotion",
    ) -> MemoryPromotionDecision:
        """Gate: una promozione a memoria consolidata / verificata è permessa
        solo con la catena completa. OFF → sempre permessa (legacy). ON →
        richiesti candidate_id, ValidationResult VALIDATED, consolidazione KAE,
        provenance, KG verification e KnowledgeState update. Il gate non esegue
        mai la promozione e non solleva mai. ``confidence`` e ``verified`` sono
        accettati per compatibilità ma non possono MAI da soli sbloccare la
        promozione nel percorso KNOWLEDGE.
        """
        if not self._enabled:
            decision = MemoryPromotionDecision(
                allowed=True, block_reason="", mode=MODE_LEGACY,
                classification=CLASS_LEGACY_ALLOWED,
            )
            self._record(decision, component, operation)
            return decision

        reasons: List[str] = []
        if not candidate_id:
            reasons.append("missing_candidate")
        if not validation_result and not validation_status:
            reasons.append("missing_validation")
        status = _normalized_validation_status(validation_result, validation_status)
        if status != VALIDATED_STATUS:
            reasons.append("validation_status_not_validated")
        if not kae_consolidation:
            reasons.append("missing_kae_consolidation")
        if not provenance:
            reasons.append("missing_provenance")
        if not kg_verified:
            reasons.append("missing_KG_verification")
        if not knowledge_state_updated:
            reasons.append("missing_KnowledgeState_update")

        if reasons:
            decision = MemoryPromotionDecision(
                allowed=False, block_reason="; ".join(reasons),
                mode=MODE_KNOWLEDGE, classification=CLASS_UNSAFE_PROMOTION,
            )
            self._record(decision, component, operation)
            return decision

        decision = MemoryPromotionDecision(
            allowed=True, block_reason="", mode=MODE_KNOWLEDGE,
            classification=CLASS_AUTHENTICATED,
        )
        self._record(decision, component, operation)
        return decision

    # ── guarded promotion ────────────────────────────────────────────────────
    def _evidence_kwargs(self, gate_evidence: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        evidence = dict(self._gate_evidence)
        if gate_evidence:
            evidence.update(gate_evidence)
        return evidence

    def promote(
        self,
        *,
        memory: Any,
        item: Any,
        target: str = "consolidated",
        confidence: float = 0.0,
        component: str = "",
        operation: str = "promote",
        gate_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Esegue la promozione secondo la modalità corrente (degradation-safe).

        LEGACY: ``memory.consolidated.add(item)`` (per i target che lo
        richiedono, aggiunge anche a ``stable_knowledge``) — identico al
        comportamento a HEAD.

        KNOWLEDGE: promuove solo con catena completa; altrimenti l'elemento NON
        viene promosso e il risultato riporta ``allowed=False`` + block_reason.
        Non solleva mai eccezioni; non perde né elimina mai l'elemento.
        """
        try:
            decision = self.promotion_allowed(
                **self._evidence_kwargs(gate_evidence),
                confidence=confidence,
                component=component,
                operation=operation,
            )
            if decision.mode == MODE_KNOWLEDGE and not decision.allowed:
                return {
                    "stored": False,
                    "target": "none",
                    "allowed": False,
                    "block_reason": decision.block_reason,
                    "mode": MODE_KNOWLEDGE,
                    "classification": decision.classification,
                }
            container = getattr(memory, "consolidated", memory)
            container.add(item)
            if target == "stable":
                stable = getattr(container, "stable_knowledge", None)
                if stable is not None:
                    stable[item.id] = item
            return {
                "stored": True,
                "target": target,
                "allowed": decision.allowed,
                "block_reason": decision.block_reason,
                "mode": decision.mode,
                "classification": decision.classification,
            }
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("MemoryPromotionRouter.promote degraded: %s", exc)
            return {
                "stored": False,
                "target": "none",
                "allowed": False,
                "block_reason": f"promotion_error:{exc}",
                "mode": MODE_KNOWLEDGE if self._enabled else MODE_LEGACY,
                "classification": CLASS_UNSAFE_PROMOTION,
            }


def classify_attempt(enabled: bool, allowed: bool, block_reason: str = "") -> str:
    """Thin wrapper over fase515.classify_promotion_attempt for router callers."""
    return classify_promotion_attempt(
        enabled=enabled, allowed=allowed, block_reason=block_reason,
    )
