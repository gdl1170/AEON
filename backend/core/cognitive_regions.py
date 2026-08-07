"""Cognitive Region registry (Modello Cognitivo Distribuito).

The cognitive system is organized in 9 functional regions, each with its own
state, metrics and learning cycle. Regions never share weights or internal
parameters: each binds to a distinct component instance and communicates with
the others only through shared semantic representations (the Knowledge Graph
as central semantic memory, written exclusively by the Knowledge Acquisition
Engine, and the memory subsystems: Knowledge / Episodic / Reasoning /
Procedural / Self).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon.cognitive_regions")


@dataclass
class CognitiveRegion:
    key: str
    name: str
    description: str
    role: str
    component: Any = None
    component_name: str = ""
    activation_count: int = 0
    last_activated_at: float = 0.0
    last_activation_ms: float = 0.0
    read_channels: List[str] = field(default_factory=list)
    write_channels: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "role": self.role,
            "component": self.component_name,
            "activation_count": self.activation_count,
            "last_activated_at": self.last_activated_at,
            "last_activation_ms": round(self.last_activation_ms, 3),
            "read_channels": list(self.read_channels),
            "write_channels": list(self.write_channels),
        }


class CognitiveRegionRegistry:
    """Holds the 9 functional regions and enforces their invariants.

    Invariants enforced at runtime:
    - each region binds to a *distinct* component instance (no shared
      weights/networks between regions);
    - every KG write is mediated by the Knowledge Acquisition Engine (the
      write-guard violations are surfaced through `kg_violations`).
    """

    ORDER = [
        "perception",
        "semantic_learning",
        "entity_recognition",
        "knowledge_acquisition",
        "validation",
        "memory_consolidation",
        "reasoning",
        "decision",
        "response_generation",
    ]

    def __init__(self) -> None:
        self.regions: Dict[str, CognitiveRegion] = {
            "perception": CognitiveRegion(
                key="perception",
                name="Percezione",
                description="Encoding degli input sensoriali (testo/domande) in rappresentazioni",
                role="input",
                read_channels=["episodic_memory"],
                write_channels=["episodic_memory"],
            ),
            "semantic_learning": CognitiveRegion(
                key="semantic_learning",
                name="Apprendimento Semantico",
                description="Estrazione di concetti/relazioni da testo non strutturato",
                role="acquisition",
                read_channels=["knowledge_graph"],
                write_channels=["knowledge_graph"],
            ),
            "entity_recognition": CognitiveRegion(
                key="entity_recognition",
                name="Riconoscimento Entità",
                description="Validazione e filtraggio dei candidati concettuali",
                role="acquisition",
                read_channels=["knowledge_graph"],
                write_channels=[],
            ),
            "knowledge_acquisition": CognitiveRegion(
                key="knowledge_acquisition",
                name="Acquisizione Conoscenza",
                description="Unico gateway di scrittura verso la Knowledge Graph",
                role="gateway",
                read_channels=["candidate_knowledge", "knowledge_graph"],
                write_channels=["knowledge_graph", "episodic_memory", "reasoning_memory"],
            ),
            "validation": CognitiveRegion(
                key="validation",
                name="Validazione",
                description="Verifica di verità e coerenza della conoscenza acquisita",
                role="acquisition",
                read_channels=["candidate_knowledge", "knowledge_graph"],
                write_channels=["candidate_knowledge"],
            ),
            "memory_consolidation": CognitiveRegion(
                key="memory_consolidation",
                name="Consolidamento Memoria",
                description="Rafforzamento dei nodi della conoscenza condivisa",
                role="acquisition",
                read_channels=["knowledge_graph", "reasoning_memory"],
                write_channels=["knowledge_graph"],
            ),
            "reasoning": CognitiveRegion(
                key="reasoning",
                name="Ragionamento",
                description="Inferenze e deduzioni su basi di conoscenza condivise",
                role="cognitive",
                read_channels=["knowledge_graph", "reasoning_memory"],
                write_channels=["reasoning_memory"],
            ),
            "decision": CognitiveRegion(
                key="decision",
                name="Decisione",
                description="Selezione della risposta/azione in base alla conoscenza",
                role="output",
                read_channels=["knowledge_graph", "episodic_memory"],
                write_channels=[],
            ),
            "response_generation": CognitiveRegion(
                key="response_generation",
                name="Generazione Risposta",
                description="Composizione della risposta finale senza scritture di conoscenza",
                role="output",
                read_channels=["knowledge_graph", "episodic_memory"],
                write_channels=[],
            ),
        }
        self._component_refs: Dict[str, str] = {}

    def bind(self, key: str, component: Any, component_name: str = "") -> None:
        """Bind a region to its component instance (telemetry only)."""
        region = self.regions.get(key)
        if region is None:
            raise KeyError(f"Unknown cognitive region: {key}")
        region.component = component
        region.component_name = component_name or type(component).__name__

    def activate(self, key: str, duration_ms: float = 0.0) -> None:
        """Register a region activation (telemetry of the learning cycle)."""
        region = self.regions.get(key)
        if region is None:
            return
        region.activation_count += 1
        region.last_activated_at = time.time()
        region.last_activation_ms = float(duration_ms)

    def assert_distinct_components(self) -> List[str]:
        """Return regions sharing a component instance (invariant check)."""
        seen: Dict[int, List[str]] = {}
        for key, region in self.regions.items():
            comp = region.component
            if comp is None:
                continue
            seen.setdefault(id(comp), []).append(key)
        return [", ".join(keys) for keys in seen.values() if len(keys) > 1]

    def snapshot(
        self,
        kg_violations: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        shared = self.assert_distinct_components()
        regions = [r.to_dict() for r in self.regions.values()]
        return {
            "architecture": "distributed",
            "regions_count": len(regions),
            "regions": regions,
            "weight_sharing_violations": shared,
            "kg_write_guard_violations": [
                {"op": v.get("op"), "message": v.get("message")}
                for v in (kg_violations or [])[-20:]
            ],
        }


def install_regions(
    registry: CognitiveRegionRegistry,
    components: Dict[str, Any],
) -> CognitiveRegionRegistry:
    """Bind the 9 regions to their live component instances.

    `components` maps region keys to component objects. Missing components
    keep the region unbound (telemetry only).
    """
    for key in CognitiveRegionRegistry.ORDER:
        comp = components.get(key)
        if comp is None:
            continue
        try:
            registry.bind(key, comp)
        except KeyError:
            log.warning("Region binding skipped: %s", key)
    return registry
