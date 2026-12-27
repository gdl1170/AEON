from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

import numpy as np


class AdaptationType(str, Enum):
    CREATED = "created"
    MODIFIED = "modified"
    MERGED = "merged"
    REPLACED = "replaced"
    PRUNED = "pruned"
    REINFORCED = "reinforced"
    SPECIALIZED = "specialized"
    GENERALIZED = "generalized"


class FitnessMetric(str, Enum):
    USAGE_FREQUENCY = "usage_frequency"
    UTILITY = "utility"
    COHERENCE = "coherence"
    CONFIDENCE = "confidence"
    RECENCY = "recency"
    DIVERSITY = "diversity"


@dataclass
class AdaptationEvent:
    id: str
    timestamp: float
    adaptation_type: str
    target_system: str
    target_id: str
    target_name: str
    previous_state: Dict = field(default_factory=dict)
    new_state: Dict = field(default_factory=dict)
    reason: str = ""
    outcome: Optional[float] = None
    context: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "timestamp": self.timestamp,
            "type": self.adaptation_type,
            "system": self.target_system,
            "target_id": self.target_id[:8],
            "target_name": self.target_name[:50],
            "reason": self.reason[:100],
            "outcome": round(self.outcome, 3) if self.outcome is not None else None,
            "age": round(time.time() - self.timestamp, 1),
        }


@dataclass
class FitnessScore:
    metric: str
    value: float
    normalized: float = 0.0
    trend: str = "stable"

    def to_dict(self) -> Dict:
        return {"metric": self.metric, "value": round(self.value, 3),
                "normalized": round(self.normalized, 3), "trend": self.trend}


@dataclass
class EvolutionaryLineage:
    id: str
    target_system: str
    target_id: str
    root_id: str
    depth: int = 0
    events: List[str] = field(default_factory=list)
    fitness_history: List[Dict] = field(default_factory=list)
    branched_from: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "system": self.target_system,
            "target_id": self.target_id[:8],
            "depth": self.depth,
            "events": len(self.events),
            "fitness_samples": len(self.fitness_history),
            "branched_from": self.branched_from[:8] if self.branched_from else None,
        }


class AdaptationTracker:
    def __init__(self):
        self.adaptations: List[AdaptationEvent] = []
        self.lineages: Dict[str, EvolutionaryLineage] = {}
        self._fitness_cache: Dict[str, List[FitnessScore]] = {}

    def record_adaptation(self, target_system: str, target_id: str,
                          target_name: str, adaptation_type: str,
                          previous_state: Dict = None, new_state: Dict = None,
                          reason: str = "", outcome: float = None,
                          context: Dict = None) -> str:
        aid = str(uuid.uuid4())[:12]
        event = AdaptationEvent(
            id=aid, timestamp=time.time(),
            adaptation_type=adaptation_type,
            target_system=target_system, target_id=target_id,
            target_name=target_name,
            previous_state=previous_state or {},
            new_state=new_state or {},
            reason=reason, outcome=outcome,
            context=context or {},
        )
        self.adaptations.append(event)

        lid = f"{target_system}:{target_id}"
        if lid not in self.lineages:
            self.lineages[lid] = EvolutionaryLineage(
                id=lid, target_system=target_system,
                target_id=target_id, root_id=target_id,
            )
        lineage = self.lineages[lid]
        lineage.events.append(aid)
        lineage.depth += 1

        if len(self.adaptations) > 10000:
            self.adaptations = self.adaptations[-5000:]
        return aid

    def get_lineage(self, target_system: str, target_id: str) -> Optional[EvolutionaryLineage]:
        return self.lineages.get(f"{target_system}:{target_id}")

    def get_adaptations(self, target_system: Optional[str] = None,
                        target_id: Optional[str] = None,
                        limit: int = 50) -> List[AdaptationEvent]:
        results = self.adaptations
        if target_system:
            results = [a for a in results if a.target_system == target_system]
        if target_id:
            results = [a for a in results if a.target_id == target_id]
        return sorted(results, key=lambda a: a.timestamp, reverse=True)[:limit]

    def compute_fitness(self, target_system: str, target_id: str,
                        ontology=None, knowledge_graph=None,
                        procedural_memory=None) -> Dict[str, FitnessScore]:
        scores = {}
        lid = f"{target_system}:{target_id}"
        adaptations = [a for a in self.adaptations
                       if a.target_system == target_system and a.target_id == target_id]

        usage = len(adaptations)
        scores["usage_frequency"] = FitnessScore(
            metric="usage_frequency", value=usage,
            normalized=min(1.0, usage / 100),
        )

        outcomes = [a.outcome for a in adaptations if a.outcome is not None]
        if outcomes:
            avg_outcome = float(np.mean(outcomes))
            scores["utility"] = FitnessScore(
                metric="utility", value=avg_outcome,
                normalized=max(0.0, min(1.0, (avg_outcome + 1) / 2)),
            )
        else:
            scores["utility"] = FitnessScore(metric="utility", value=0.0)

        if target_system == "ontology" and ontology:
            node = ontology.get_node(target_id)
            if node:
                scores["confidence"] = FitnessScore(
                    metric="confidence", value=node.confidence,
                    normalized=node.confidence,
                )
                rel_count = len(ontology.get_relations(target_id))
                scores["coherence"] = FitnessScore(
                    metric="coherence", value=rel_count,
                    normalized=min(1.0, rel_count / 20),
                )

        elif target_system == "knowledge_graph" and knowledge_graph:
            node = knowledge_graph.get_node(target_id)
            if node:
                scores["confidence"] = FitnessScore(
                    metric="confidence", value=node.confidence,
                    normalized=node.confidence,
                )
                edge_count = len(knowledge_graph.get_edges(target_id))
                scores["coherence"] = FitnessScore(
                    metric="coherence", value=edge_count,
                    normalized=min(1.0, edge_count / 20),
                )

        elif target_system == "procedural" and procedural_memory:
            proc = procedural_memory.get_procedure(target_id)
            if proc:
                scores["confidence"] = FitnessScore(
                    metric="confidence", value=proc.confidence,
                    normalized=proc.confidence,
                )
                scores["utility"] = FitnessScore(
                    metric="utility", value=proc.success_rate,
                    normalized=proc.success_rate,
                )

        self._fitness_cache[lid] = list(scores.values())
        return scores

    def prune_low_fitness(self, threshold: float = 0.2,
                          ontology=None, knowledge_graph=None,
                          procedural_memory=None, kg_remove=None) -> Dict[str, List[str]]:
        pruned = {"ontology": [], "knowledge_graph": [], "procedural": []}

        for lid, lineage in list(self.lineages.items()):
            system, tid = lid.split(":", 1)
            scores = self.compute_fitness(
                system, tid, ontology, knowledge_graph, procedural_memory,
            )
            avg_norm = float(np.mean([s.normalized for s in scores.values()])) if scores else 0
            if avg_norm < threshold:
                if system == "ontology" and ontology:
                    ontology.remove_node(tid)
                    pruned["ontology"].append(tid)
                elif system == "knowledge_graph" and knowledge_graph:
                    # KG removal must flow through the KAE single gateway
                    # (PHASE 3 INV-01). Callers pass kg_remove = KAE.remove_node;
                    # a direct knowledge_graph.remove_node here is rejected by
                    # the write guard (fail-closed).
                    remover = kg_remove if callable(kg_remove) else knowledge_graph.remove_node
                    if remover(tid):
                        pruned["knowledge_graph"].append(tid)
                elif system == "procedural" and procedural_memory:
                    procedural_memory.remove_procedure(tid)
                    pruned["procedural"].append(tid)
                self.lineages.pop(lid, None)

        return pruned

    def get_evolutionary_trends(self) -> Dict:
        if not self.adaptations:
            return {"adaptations": 0, "lineages": 0}
        types = {}
        systems = {}
        for a in self.adaptations:
            types[a.adaptation_type] = types.get(a.adaptation_type, 0) + 1
            systems[a.target_system] = systems.get(a.target_system, 0) + 1
        recent = sorted(
            self.adaptations, key=lambda a: a.timestamp, reverse=True,
        )[:20]
        return {
            "total_adaptations": len(self.adaptations),
            "total_lineages": len(self.lineages),
            "adaptation_types": types,
            "systems": systems,
            "avg_depth": round(
                float(np.mean([l.depth for l in self.lineages.values()])), 1
            ) if self.lineages else 0,
            "recent_adaptations": [a.to_dict() for a in recent[:10]],
            "oldest_lineage": min(
                (l.to_dict() for l in self.lineages.values()),
                key=lambda x: x.get("depth", 0),
            ) if self.lineages else None,
            "deepest_lineage": max(
                (l.to_dict() for l in self.lineages.values()),
                key=lambda x: x.get("depth", 0),
            ) if self.lineages else None,
        }

    def get_state(self) -> Dict:
        return self.get_evolutionary_trends()
