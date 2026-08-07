"""FASE 5.15 — CognitiveMemoryController promotion authority adapter.

Wraps :class:`MemoryPromotionRouter` for the ``CognitiveMemoryController``
promotion sites: the ``consolidate`` status promotion (UNCERTAIN → VALIDATED)
and the ``store`` confidence promotion (verified = confidence > 0.7 →
consolidated). The adapter is the only surface the controller talks to for
those promotions; the flag and the gate live in the core router.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from core.memory_promotion_router import MemoryPromotionRouter


class MemoryConsolidationRouter:
    """Adapter over the memory promotion authority router for the CMC."""

    COMPONENT = "cognitive_memory_controller"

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

    def promotion_allowed(self, **evidence: Any) -> Any:
        return self._router.promotion_allowed(
            **evidence, component=self.COMPONENT, operation="promotion")

    def consolidate_promotion_allowed(self, **evidence: Any) -> Any:
        return self._router.promotion_allowed(
            **evidence, component=self.COMPONENT, operation="consolidate")

    def store_promotion_allowed(self, **evidence: Any) -> Any:
        return self._router.promotion_allowed(
            **evidence, component=self.COMPONENT, operation="store")
