"""Semantic memory: each fact the KAE consolidates also enters the SemanticGraph.

The Knowledge Graph stays the single source of truth (INV-11: the KAE is its
only writer). The SemanticGraph is a projection of it in embedding space, the
memory the engine uses to map neurons to concepts. It receives only what the
KAE validated, through the same knowledge hook as the evolutionary-memory
projection, and never writes back.

Idempotent per consolidated edge: the same edge projected twice reinforces
nothing. Fully guarded: a failure here never affects acquisition.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Set

import numpy as np

from core.error_handling import log_silent_error

SOURCE = "knowledge_consolidation"


class SemanticGraphProjection:
    def __init__(self, semantic_graph: Any, embed_fn: Optional[Callable[[str], Any]] = None) -> None:
        # A provider (callable) is accepted because the owner replaces the graph
        # on reset; the projection then follows the current one.
        self._source = semantic_graph
        self._embed_fn = embed_fn
        self._projected: Set[str] = set()
        self._projected_into: Any = None

    @property
    def _graph(self) -> Any:
        graph = self._source() if callable(self._source) else self._source
        if graph is not self._projected_into:
            self._projected = set()
            self._projected_into = graph
        return graph

    def _embed(self, text: str) -> Optional[np.ndarray]:
        if self._embed_fn is None:
            return None
        try:
            vec = np.asarray(self._embed_fn(text), dtype=float)
        except Exception as exc:
            log_silent_error("semantic_graph_projection", "embed", exc=exc)
            return None
        return vec if vec.ndim == 1 and vec.size else None

    def _concept(self, label: str, confidence: float, context: str,
                 stored: Any = None) -> Optional[str]:
        existing = self._graph.find_concept(label)
        if existing is not None:
            return existing.id
        # A graph node already carries the encoding of its label (same vector,
        # bit for bit): encoding 3,000 labels again took 24 s at every boot.
        embedding = (np.asarray(stored, dtype=float) if stored is not None and np.any(stored)
                     else self._embed(label))
        if embedding is None:
            return None
        return self._graph.add_concept(label, embedding, source=SOURCE,
                                       confidence=confidence, context=context)

    def on_knowledge_validated(self, payload: Dict[str, Any]) -> None:
        try:
            graph = self._graph
            if graph is None:
                return
            subject = str(payload.get("subject") or "").strip()
            predicate = str(payload.get("predicate") or "").strip()
            obj = str(payload.get("object") or "").strip()
            if not subject or not predicate or not obj:
                return
            key = str(payload.get("edge_id") or payload.get("candidate_id")
                      or f"{subject.casefold()}|{predicate}|{obj.casefold()}")
            if key in self._projected:
                return
            confidence = float(payload.get("confidence") or 0.0)
            context = f"{subject} {predicate} {obj}"[:100]
            source_id = self._concept(
                subject, confidence, context, payload.get("subject_embedding"))
            target_id = self._concept(
                obj, confidence, context, payload.get("object_embedding"))
            if source_id is None or target_id is None:
                return
            graph.relate(source_id, target_id, relation_type=predicate,
                               weight=max(0.0, min(1.0, confidence)))
            self._projected.add(key)
        except Exception as exc:
            log_silent_error("semantic_graph_projection", "on_knowledge_validated", exc=exc)

    def project_existing(self, knowledge_graph: Any) -> int:
        """Project the consolidated edges already in the graph (after a restore)."""
        from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX

        count = 0
        nodes = getattr(knowledge_graph, "nodes", None) or {}
        edges = sorted(getattr(knowledge_graph, "edges", None) or [],
                       key=lambda e: str(getattr(e, "id", "")))
        for edge in edges:
            if getattr(edge, "obsolete", False):
                continue
            rules = [str(r) for r in (getattr(edge, "rules", None) or [])]
            if not any(r.startswith(VALIDATED_RULE_PREFIX) for r in rules):
                continue
            source, target = nodes.get(edge.source_id), nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            before = len(self._projected)
            self.on_knowledge_validated({
                "subject": getattr(source, "label", ""),
                "predicate": getattr(edge, "relation_type", ""),
                "object": getattr(target, "label", ""),
                "confidence": getattr(edge, "confidence", 0.0),
                "edge_id": getattr(edge, "id", None),
                "subject_embedding": getattr(source, "embedding", None),
                "object_embedding": getattr(target, "embedding", None),
            })
            count += len(self._projected) - before
        return count
