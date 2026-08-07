"""KnowledgeEvolution: evidence decay, reinforcement, versioning.

Tracks the lifecycle of evidence over time:
- Decay: old evidence loses strength
- Reinforcement: confirmed evidence gains strength
- Correction: contradicted evidence loses strength
- Versioning: knowledge state snapshots
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .evidence_graph import EvidenceGraph, EvidenceNode, EvidenceEdge


@dataclass
class KnowledgeVersion:
    version_id: str
    timestamp: float
    node_count: int
    edge_count: int
    avg_confidence: float
    snapshot: Dict[str, Any]
    description: str = ""


@dataclass
class EvolutionEvent:
    event_type: str  # decay, reinforce, correct, add, remove
    node_id: str
    old_confidence: float
    new_confidence: float
    reason: str
    timestamp: float


class KnowledgeEvolution:
    """Manages the lifecycle of knowledge in the evidence graph."""

    DECAY_RATE_PER_DAY = 0.02
    REINFORCEMENT_BOOST = 0.08
    CORRECTION_PENALTY = 0.20
    MIN_CONFIDENCE = 0.05
    MAX_CONFIDENCE = 0.99
    VERSION_SNAPSHOT_INTERVAL = 100  # events between snapshots

    def __init__(self) -> None:
        self.versions: List[KnowledgeVersion] = []
        self.events: List[EvolutionEvent] = []
        self._event_count = 0

    def apply_decay(self, graph: EvidenceGraph, elapsed_seconds: float) -> List[EvolutionEvent]:
        elapsed_days = elapsed_seconds / 86400.0
        events = []
        for node in graph.nodes:
            if node.confidence <= self.MIN_CONFIDENCE:
                continue
            decay = self.DECAY_RATE_PER_DAY * elapsed_days
            # Decay is slower for more recent evidence
            age_days = (time.time() - node.timestamp) / 86400.0
            age_factor = max(0.3, 1.0 - age_days * 0.01)
            actual_decay = decay * age_factor
            new_conf = max(self.MIN_CONFIDENCE, node.confidence - actual_decay)
            if new_conf != node.confidence:
                old = node.confidence
                node.confidence = new_conf
                ev = EvolutionEvent(
                    event_type="decay",
                    node_id=node.id,
                    old_confidence=old,
                    new_confidence=new_conf,
                    reason=f"Decadimento naturale ({elapsed_days:.1f} giorni)",
                    timestamp=time.time(),
                )
                events.append(ev)
        self.events.extend(events)
        self._event_count += len(events)
        self._maybe_snapshot(graph)
        return events

    def reinforce(self, graph: EvidenceGraph, node_id: str, reason: str = "Confermato da feedback") -> Optional[EvolutionEvent]:
        node = graph.get_node(node_id)
        if not node:
            return None
        old = node.confidence
        node.confidence = min(self.MAX_CONFIDENCE, node.confidence + self.REINFORCEMENT_BOOST)
        ev = EvolutionEvent(
            event_type="reinforce",
            node_id=node_id,
            old_confidence=old,
            new_confidence=node.confidence,
            reason=reason,
            timestamp=time.time(),
        )
        self.events.append(ev)
        self._event_count += 1
        self._maybe_snapshot(graph)
        return ev

    def correct(self, graph: EvidenceGraph, node_id: str, reason: str = "Contraddetto da nuova evidenza") -> Optional[EvolutionEvent]:
        node = graph.get_node(node_id)
        if not node:
            return None
        old = node.confidence
        node.confidence = max(self.MIN_CONFIDENCE, node.confidence - self.CORRECTION_PENALTY)
        ev = EvolutionEvent(
            event_type="correct",
            node_id=node_id,
            old_confidence=old,
            new_confidence=node.confidence,
            reason=reason,
            timestamp=time.time(),
        )
        self.events.append(ev)
        self._event_count += 1
        self._maybe_snapshot(graph)
        return ev

    def strengthen_edge(self, graph: EvidenceGraph, source_id: str, target_id: str, boost: float = 0.1) -> Optional[EvidenceEdge]:
        for edge in graph.edges:
            if edge.source_id == source_id and edge.target_id == target_id:
                old = edge.strength
                edge.strength = min(1.0, edge.strength + boost)
                return edge
        return None

    def weaken_edge(self, graph: EvidenceGraph, source_id: str, target_id: str, penalty: float = 0.15) -> Optional[EvidenceEdge]:
        for edge in graph.edges:
            if edge.source_id == source_id and edge.target_id == target_id:
                old = edge.strength
                edge.strength = max(0.0, edge.strength - penalty)
                return edge
        return None

    def _maybe_snapshot(self, graph: EvidenceGraph) -> None:
        if self._event_count % self.VERSION_SNAPSHOT_INTERVAL != 0:
            return
        avg_conf = sum(n.confidence for n in graph.nodes) / len(graph.nodes) if graph.nodes else 0
        version = KnowledgeVersion(
            version_id=f"v{len(self.versions) + 1}",
            timestamp=time.time(),
            node_count=len(graph.nodes),
            edge_count=len(graph.edges),
            avg_confidence=avg_conf,
            snapshot={
                "nodes": {n.id: n.confidence for n in graph.nodes},
                "edges": [{"s": e.source_id, "t": e.target_id, "str": e.strength} for e in graph.edges],
            },
            description=f"Auto-snapshot after {self._event_count} events",
        )
        self.versions.append(version)

    def get_evolution_summary(self) -> Dict[str, Any]:
        type_counts = {}
        for ev in self.events:
            type_counts[ev.event_type] = type_counts.get(ev.event_type, 0) + 1
        return {
            "total_events": len(self.events),
            "by_type": type_counts,
            "versions": len(self.versions),
            "recent_events": [
                {
                    "type": ev.event_type,
                    "node": ev.node_id,
                    "old": round(ev.old_confidence, 3),
                    "new": round(ev.new_confidence, 3),
                }
                for ev in self.events[-5:]
            ],
        }
