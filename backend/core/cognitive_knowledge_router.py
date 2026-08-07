"""FASE 5.14 — Cognitive Learning KG authority adapter.

Wraps :class:`KGWriteRouter` for the ``CognitiveLearningController`` write
sites (the direct KG writes of ``_update_ontology`` and ``_handle_contradiction``
used when the controller is not wired to the Knowledge Acquisition Engine).
The adapter is the only surface the controller talks to for those writes; the
flag and the gate live in the core router.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from core.kg_authority_router import KGWriteRouter


class CognitiveKnowledgeRouter:
    """Adapter over the KG authority router for the learning controller."""

    COMPONENT = "cognitive_learning_controller"

    def __init__(
        self,
        enabled: Optional[bool] = None,
        metrics: Any = None,
        audit: Any = None,
    ) -> None:
        self._router = KGWriteRouter(enabled=enabled, metrics=metrics, audit=audit)

    def is_enabled(self) -> bool:
        return self._router.is_enabled()

    def mode(self) -> str:
        return self._router.mode()

    def set_evidence(self, **evidence: Any) -> None:
        self._router.set_evidence(**evidence)

    def clear_evidence(self) -> None:
        self._router.clear_evidence()

    def write_allowed(self, **evidence: Any) -> Any:
        return self._router.write_allowed(
            **evidence, component=self.COMPONENT, operation="write")

    def write_node(
        self,
        *,
        kg: Any,
        label: str,
        embed_fn: Optional[Callable] = None,
        context: Optional[str] = None,
        node_type: str = "concept",
        confidence: float = 0.5,
        source: str = "cognitive_learning_controller",
        description: str = "",
        properties: Optional[Dict[str, Any]] = None,
        gate_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return self._router.write_node(
            kg=kg, label=label, embed_fn=embed_fn, context=context,
            node_type=node_type, confidence=confidence, source=source,
            description=description, properties=properties,
            component=self.COMPONENT, operation="_update_ontology",
            gate_evidence=gate_evidence,
        )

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
        source: str = "cognitive_learning_controller",
        evidence: Optional[List[str]] = None,
        kind: str = "fact",
        premises: Optional[List[str]] = None,
        rules: Optional[List[str]] = None,
        provenance: Any = None,
        gate_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return self._router.write_edge(
            kg=kg, source_label=source_label, target_label=target_label,
            predicate=predicate, embed_fn=embed_fn, context=context,
            confidence=confidence, source=source, evidence=evidence,
            kind=kind, premises=premises, rules=rules, provenance=provenance,
            component=self.COMPONENT, operation="_handle_contradiction",
            gate_evidence=gate_evidence,
        )
