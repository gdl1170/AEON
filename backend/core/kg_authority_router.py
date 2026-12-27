"""FASE 5.14 — KG write authority router.

Single decision point for Knowledge Graph writes that historically bypassed
the Knowledge Acquisition Engine (semantic learning layer and cognitive
learning controller direct ``safe_add_*`` calls).

    KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED = false (default)
        → LEGACY: the router forwards to the low-level ingestion exactly as
          the legacy code did. The shared-KG write guard applies unchanged:
          a write outside ``authorized_write()`` still raises exactly as at
          HEAD (byte-identical behaviour, including for the write-guard
          violation paths).

    KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED = true
        → KNOWLEDGE: the write is executed only inside ``authorized_write()``
          AND after the full verified chain is present:

            candidate id → ValidationPipeline VALIDATED → KAE context →
            provenance → verified rule

        → without the chain the write is blocked (``allowed=False`` +
          ``block_reason``): never written, never lost, never promoted. The
          gate itself never raises.

The router is additive and reversible. It does not modify CandidateStore /
ValidationPipeline / KAE / KnowledgeState / persistence / schema, and it
never performs a write on the KAE path unless the gate explicitly allows it.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from core.error_handling import log_silent_error
from core.fase514 import (
    CLASS_AUTHORIZED,
    CLASS_BLOCKED,
    CLASS_LEGACY_BYPASS,
    KGAuthorityAuditLog,
    KGAuthorityMetrics,
    classify_write_attempt,
)

log = logging.getLogger("aeon")

# Feature flag (default OFF → legacy behaviour).
ENV_KG_AUTHORITY = "KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED"

MODE_LEGACY = "legacy"
MODE_KNOWLEDGE = "knowledge"

# Stato di validazione richiesto dalla catena (KnowledgeStatus.VALIDATED).
VALIDATED_STATUS = "validated"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def is_kg_authority_enabled() -> bool:
    """Read the current feature flag. Default is OFF (legacy)."""
    return _env_bool(ENV_KG_AUTHORITY)


def _normalized_validation_status(validation_result: Any, validation_status: Optional[str]) -> str:
    if validation_status:
        return str(validation_status).strip().lower()
    if validation_result is not None:
        status = getattr(validation_result, "status", "") or ""
        return str(status).strip().lower()
    return ""


@dataclass(frozen=True)
class KGWriteDecision:
    """Esito del gate di scrittura sul Knowledge Graph.

    ``allowed=False`` con ``block_reason`` esplicativo quando la catena
    verificata non è completa.
    """

    allowed: bool
    block_reason: str
    mode: str
    classification: str


class KGWriteRouter:
    """Decide se una scrittura sul KG (fuori dal percorso KAE standard) è
    autorizzata. Istanziazione per-uso: il flag viene riletto da env, così
    attivazione / rollback sono immediati senza riavvio.
    """

    def __init__(
        self,
        enabled: Optional[bool] = None,
        metrics: Optional[KGAuthorityMetrics] = None,
        audit: Optional[KGAuthorityAuditLog] = None,
    ) -> None:
        self._enabled = is_kg_authority_enabled() if enabled is None else bool(enabled)
        self._metrics = metrics
        self._audit = audit
        self._gate_evidence: Dict[str, Any] = {}

    def is_enabled(self) -> bool:
        return self._enabled

    def mode(self) -> str:
        return MODE_KNOWLEDGE if self._enabled else MODE_LEGACY

    # ── evidence ─────────────────────────────────────────────────────────────
    def set_evidence(self, **evidence: Any) -> None:
        """Inietta l'evidenza della catena verificata per le scritture."""
        self._gate_evidence = dict(evidence)

    def clear_evidence(self) -> None:
        self._gate_evidence = {}

    def gate_evidence(self) -> Dict[str, Any]:
        return dict(self._gate_evidence)

    # ── recording ────────────────────────────────────────────────────────────
    def _record(self, decision: KGWriteDecision, component: str, operation: str) -> None:
        if self._metrics is not None:
            self._metrics.record_attempt(
                allowed=decision.allowed,
                legacy=(decision.mode == MODE_LEGACY),
                block_reason=decision.block_reason,
            )
        if self._audit is not None:
            self._audit.record(
                component=component or "unknown",
                operation=operation or "write",
                decision="allowed" if decision.allowed else "blocked",
                reason=decision.block_reason,
                mode=decision.mode,
                classification=decision.classification,
            )

    # ── gate ─────────────────────────────────────────────────────────────────
    def write_allowed(
        self,
        *,
        candidate_id: Any = None,
        validation_result: Any = None,
        validation_status: Optional[str] = None,
        kae_context: bool = False,
        provenance: Any = None,
        verified_rule: Any = None,
        confidence: float = 0.0,
        component: str = "",
        operation: str = "write",
    ) -> KGWriteDecision:
        """Gate: una scrittura sul KG fuori dal KAE è permessa solo con la
        catena completa. OFF → sempre permessa (legacy). ON → richiesti
        candidate_id, ValidationResult VALIDATED, contesto KAE, provenance e
        verified rule. Il gate non esegue mai la scrittura e non solleva mai.
        ``confidence`` è accettata per compatibilità ma non può MAI da sola
        sbloccare la scrittura nel percorso KNOWLEDGE.
        """
        if not self._enabled:
            decision = KGWriteDecision(
                allowed=True, block_reason="", mode=MODE_LEGACY,
                classification=CLASS_LEGACY_BYPASS,
            )
            self._record(decision, component, operation)
            return decision

        reasons: List[str] = []
        if not candidate_id:
            reasons.append("missing_candidate")
        if not validation_result and not validation_status:
            reasons.append("missing_validation_result")
        status = _normalized_validation_status(validation_result, validation_status)
        if status != VALIDATED_STATUS:
            reasons.append("validation_status_not_validated")
        if not kae_context:
            reasons.append("missing_kae_context")
        if not provenance:
            reasons.append("missing_provenance")
        if not verified_rule:
            reasons.append("missing_verified_rule")

        if reasons:
            decision = KGWriteDecision(
                allowed=False, block_reason="; ".join(reasons),
                mode=MODE_KNOWLEDGE, classification=CLASS_BLOCKED,
            )
            self._record(decision, component, operation)
            return decision

        decision = KGWriteDecision(
            allowed=True, block_reason="", mode=MODE_KNOWLEDGE,
            classification=CLASS_AUTHORIZED,
        )
        self._record(decision, component, operation)
        return decision

    # ── guarded writes ───────────────────────────────────────────────────────
    def _evidence_kwargs(self, gate_evidence: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        evidence = dict(self._gate_evidence)
        if gate_evidence:
            evidence.update(gate_evidence)
        return evidence

    def write_node(
        self,
        *,
        kg: Any,
        label: str,
        embed_fn: Optional[Callable] = None,
        context: Optional[str] = None,
        node_type: str = "concept",
        confidence: float = 0.5,
        source: str = "derived",
        description: str = "",
        properties: Optional[Dict[str, Any]] = None,
        component: str = "",
        operation: str = "write_node",
        gate_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Esegue la scrittura di un nodo secondo la modalità corrente.

        LEGACY: forward byte-identico al vecchio ``safe_add_node`` diretto
        (le stesse eccezioni del write guard si propagano come a HEAD).

        KNOWLEDGE: scrive solo dentro ``authorized_write()`` E con catena
        completa; altrimenti ``allowed=False`` e nessuna scrittura.
        """
        from core.graph_ingestion import safe_add_node

        if not self._enabled:
            node_id = safe_add_node(
                kg, label, embed_fn=embed_fn, context=context,
                node_type=node_type, confidence=confidence, source=source,
                description=description, properties=properties,
            )
            return {
                "node_id": node_id, "mode": MODE_LEGACY,
                "allowed": True, "block_reason": "",
            }

        decision = self.write_allowed(
            **self._evidence_kwargs(gate_evidence),
            component=component, operation=operation,
        )
        if not decision.allowed:
            return {
                "node_id": None, "mode": MODE_KNOWLEDGE,
                "allowed": False, "block_reason": decision.block_reason,
            }
        from core.knowledge_acquisition_engine import authorized_write

        with authorized_write():
            node_id = safe_add_node(
                kg, label, embed_fn=embed_fn, context=context,
                node_type=node_type, confidence=confidence, source=source,
                description=description, properties=properties,
            )
        if node_id is not None:
            self._mark_dirty()
        return {
            "node_id": node_id, "mode": MODE_KNOWLEDGE,
            "allowed": True, "block_reason": "",
        }

    def write_edge(
        self,
        *,
        kg: Any,
        source_label: str,
        target_label: str,
        predicate: Any,
        embed_fn: Optional[Callable] = None,
        context: Optional[str] = None,
        confidence: float = 0.5,
        source: str = "derived",
        evidence: Optional[List[str]] = None,
        kind: str = "fact",
        premises: Optional[List[str]] = None,
        rules: Optional[List[str]] = None,
        provenance: Any = None,
        component: str = "",
        operation: str = "write_edge",
        gate_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Esegue la scrittura di un edge secondo la modalità corrente."""
        from core.graph_ingestion import safe_add_edge

        if not self._enabled:
            edge_id = safe_add_edge(
                kg, source_label, target_label, predicate,
                embed_fn=embed_fn, context=context, confidence=confidence,
                source=source, evidence=evidence, kind=kind,
                premises=premises, rules=rules, provenance=provenance,
            )
            return {
                "edge_id": edge_id, "mode": MODE_LEGACY,
                "allowed": True, "block_reason": "",
            }

        decision = self.write_allowed(
            **self._evidence_kwargs(gate_evidence),
            component=component, operation=operation,
        )
        if not decision.allowed:
            return {
                "edge_id": None, "mode": MODE_KNOWLEDGE,
                "allowed": False, "block_reason": decision.block_reason,
            }
        from core.knowledge_acquisition_engine import authorized_write

        with authorized_write():
            edge_id = safe_add_edge(
                kg, source_label, target_label, predicate,
                embed_fn=embed_fn, context=context, confidence=confidence,
                source=source, evidence=evidence, kind=kind,
                premises=premises, rules=rules, provenance=provenance,
            )
        if edge_id is not None:
            self._mark_dirty()
        return {
            "edge_id": edge_id, "mode": MODE_KNOWLEDGE,
            "allowed": True, "block_reason": "",
        }

    @staticmethod
    def _mark_dirty() -> None:
        try:
            from core.persistence import mark_dirty
            mark_dirty("knowledge_graph")
        except Exception as exc:
            log_silent_error("kg_authority_router", "internal", exc=exc)


def classify_attempt(enabled: bool, allowed: bool, block_reason: str = "",
                     direct_write: bool = False) -> str:
    """Thin wrapper over fase514.classify_write_attempt for router callers."""
    return classify_write_attempt(
        enabled=enabled, allowed=allowed, block_reason=block_reason,
        direct_write=direct_write,
    )
