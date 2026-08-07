"""FASE 5.15 — EvolutionaryMemory promotion authority adapter.

Wraps :class:`MemoryPromotionRouter` for the ``EvolutionaryMemory`` promotion
sites: the confidence-threshold promotion (``store_experience_raw``), the
automatic consolidation (``store_experience``), the explicit promotion
(``promote_to_consolidated``) and the verified-flag promotion
(``ConsolidatedMemory.consolidate`` / ``advanced_consolidation``).

The adapter derives chain evidence from the ``KnowledgeItem`` fields where
present (``candidate_id``, ``validation_source``, ``provenance``) and lets the
caller override / complete it. The flag and the gate live in the core router.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from core.memory_promotion_router import MemoryPromotionRouter


def _item_evidence(item: Any) -> Dict[str, Any]:
    """Best-effort derivation of chain evidence from a KnowledgeItem."""
    if item is None:
        return {}
    return {
        "candidate_id": getattr(item, "candidate_id", None),
        "validation_status": getattr(item, "validation_source", "") or None,
        "provenance": getattr(item, "provenance", None),
        "kg_verified": bool(getattr(item, "kg_verified", False)),
        "knowledge_state_updated": bool(getattr(item, "knowledge_state_updated", False)),
        "kae_consolidation": bool(getattr(item, "kae_consolidation", False)),
    }


class EvolutionaryMemoryRouter:
    """Adapter over the memory promotion authority router for evolutionary
    memory."""

    COMPONENT = "evolutionary_memory"

    def __init__(
        self,
        enabled: Optional[bool] = None,
        metrics: Any = None,
        audit: Any = None,
    ) -> None:
        self._router = MemoryPromotionRouter(enabled=enabled, metrics=metrics, audit=audit)

    def is_enabled(self) -> bool:
        return self._router.is_enabled()

    def mode(self) -> str:
        return self._router.mode()

    def set_evidence(self, **evidence: Any) -> None:
        self._router.set_evidence(**evidence)

    def clear_evidence(self) -> None:
        self._router.clear_evidence()

    def gate_evidence(self) -> Dict[str, Any]:
        return self._router.gate_evidence()

    def promotion_allowed(
        self,
        item: Any = None,
        operation: str = "promotion",
        **evidence: Any,
    ) -> Any:
        merged: Dict[str, Any] = {}
        merged.update(_item_evidence(item))
        merged.update(self._router.gate_evidence())
        merged.update(evidence)
        return self._router.promotion_allowed(
            **merged, component=self.COMPONENT, operation=operation)

    def confidence_promotion_allowed(self, item: Any = None, **evidence: Any) -> Any:
        return self.promotion_allowed(item=item, operation="store_experience_raw", **evidence)

    def verified_promotion_allowed(self, item: Any = None, **evidence: Any) -> Any:
        return self.promotion_allowed(item=item, operation="consolidate", **evidence)

    def automatic_consolidation_allowed(self, item: Any = None, **evidence: Any) -> Any:
        return self.promotion_allowed(item=item, operation="store_experience", **evidence)
