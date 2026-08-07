from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np


class SimulationStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PRUNED = "pruned"


class SimulationType(str, Enum):
    PROCEDURAL = "procedural"
    CAUSAL = "causal"
    COUNTERFACTUAL = "counterfactual"
    PREDICTIVE = "predictive"
    EXPLORATORY = "exploratory"
    WHAT_IF = "what_if"


@dataclass
class SimulatedStep:
    id: str
    description: str
    order: int
    expected_outcome: str
    actual_outcome: Optional[str] = None
    confidence: float = 0.5
    duration_estimate: float = 0.0
    state_before: Dict = field(default_factory=dict)
    state_after: Dict = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "description": self.description[:80],
            "order": self.order,
            "expected_outcome": self.expected_outcome[:80],
            "actual_outcome": (self.actual_outcome or "")[:80],
            "confidence": round(self.confidence, 3),
            "duration_estimate": round(self.duration_estimate, 2),
            "errors": self.errors[:3],
        }


@dataclass
class SimulationResult:
    id: str
    simulation_type: str
    scenario: str
    steps: List[SimulatedStep]
    final_outcome: Optional[str] = None
    overall_confidence: float = 0.0
    predicted_utility: float = 0.0
    risks: List[str] = field(default_factory=list)
    status: str = SimulationStatus.PENDING.value
    created_at: float = field(default_factory=time.time)
    duration: float = 0.0
    accuracy: Optional[float] = None
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "type": self.simulation_type,
            "scenario": self.scenario[:80],
            "steps": len(self.steps),
            "outcome": (self.final_outcome or "")[:80],
            "confidence": round(self.overall_confidence, 3),
            "utility": round(self.predicted_utility, 3),
            "risks": self.risks[:3],
            "status": self.status,
            "duration": round(self.duration, 2),
            "accuracy": round(self.accuracy, 3) if self.accuracy is not None else None,
        }


@dataclass
class Counterfactual:
    id: str
    antecedent: str
    antecedent_fact: str
    consequent: str
    plausibility: float
    confidence: float
    simulation_id: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "antecedent": self.antecedent[:60],
            "consequent": self.consequent[:60],
            "plausibility": round(self.plausibility, 3),
            "confidence": round(self.confidence, 3),
        }


class SimulationEngine:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.results: List[SimulationResult] = []
        self.counterfactuals: List[Counterfactual] = []
        self._accuracy_history: List[float] = []

    def simulate_procedure(self, procedure_id: str, procedure_memory=None,
                           ontology=None, knowledge_graph=None,
                           context: Dict = None) -> Optional[SimulationResult]:
        if not procedure_memory:
            return None
        proc = procedure_memory.get_procedure(procedure_id)
        if not proc:
            return None

        context = context or {}
        sid = str(uuid.uuid4())[:8]
        steps = []
        overall_conf = proc.confidence

        for s in proc.steps:
            predicted = self._predict_step_outcome(s, proc, ontology, knowledge_graph)
            steps.append(SimulatedStep(
                id=str(uuid.uuid4())[:8],
                description=s.description,
                order=s.order,
                expected_outcome=predicted.get("outcome", "unknown"),
                confidence=predicted.get("confidence", s.confidence),
                duration_estimate=s.expected_duration,
                state_before=predicted.get("state_before", {}),
                state_after=predicted.get("state_after", {}),
                errors=predicted.get("errors", []),
            ))
            overall_conf *= predicted.get("confidence", 0.9)

        risks = self._assess_risks(steps, ontology, knowledge_graph)
        utility = proc.success_rate * overall_conf * (1.0 - len(risks) * 0.1)

        result = SimulationResult(
            id=sid, simulation_type=SimulationType.PROCEDURAL.value,
            scenario=f"Simulate: {proc.name}", steps=steps,
            final_outcome=f"Predicted success rate: {utility:.2f}",
            overall_confidence=overall_conf,
            predicted_utility=max(0.0, utility),
            risks=risks, status=SimulationStatus.COMPLETED.value,
            metadata={"procedure_id": procedure_id, "procedure_name": proc.name},
        )
        self.results.append(result)
        if len(self.results) > 500:
            self.results = self.results[-200:]
        return result

    def _predict_step_outcome(self, step, procedure, ontology,
                               knowledge_graph) -> Dict:
        result = {"outcome": "unknown", "confidence": step.confidence,
                  "errors": [], "state_before": {}, "state_after": {}}
        step_emb = step.embedding
        if ontology and step_emb is not None:
            similar = ontology.search(step_emb, top_k=3)
            if similar:
                avg_conf = float(np.mean([n.confidence for n in similar]))
                result["confidence"] = avg_conf * step.confidence
                result["outcome"] = f"similar to: {similar[0].name}"
        if knowledge_graph and step_emb is not None:
            similar = knowledge_graph.search(step_emb, top_k=3)
            if similar:
                pass
        return result

    def _assess_risks(self, steps: List[SimulatedStep],
                      ontology=None, knowledge_graph=None) -> List[str]:
        risks = []
        for s in steps:
            if s.confidence < 0.3:
                risks.append(f"Low confidence step {s.order}")
        total_duration = sum(s.duration_estimate for s in steps)
        if total_duration > 3600:
            risks.append("Long execution time")
        return risks[:5]

    def simulate_counterfactual(self, antecedent: str, antecedent_fact: str,
                                 consequent: str, ontology=None,
                                 knowledge_graph=None) -> Counterfactual:
        cid = str(uuid.uuid4())[:8]
        plausibility = 0.5
        confidence = 0.3

        if ontology:
            q_emb = self.embed_fn(f"{antecedent} {consequent}")
            similar = ontology.search(q_emb, top_k=5)
            if similar:
                evidence_conf = float(np.mean([n.confidence for n in similar[:3]]))
                plausibility = min(1.0, evidence_conf * 0.7 + 0.2)
                confidence = min(1.0, evidence_conf * 0.6)

        if knowledge_graph:
            q_emb = self.embed_fn(f"{antecedent} {consequent}")
            similar = knowledge_graph.search(q_emb, top_k=5)
            if similar:
                kg_conf = float(np.mean([n.confidence for n in similar[:3]]))
                plausibility = min(1.0, plausibility + kg_conf * 0.2)
                confidence = min(1.0, confidence + kg_conf * 0.15)

        cf = Counterfactual(
            id=cid, antecedent=antecedent, antecedent_fact=antecedent_fact,
            consequent=consequent, plausibility=plausibility,
            confidence=confidence, simulation_id="",
        )
        self.counterfactuals.append(cf)
        if len(self.counterfactuals) > 500:
            self.counterfactuals = self.counterfactuals[-200:]
        return cf

    def simulate_predictive(self, query: str, context: Dict = None,
                             ontology=None, knowledge_graph=None,
                             procedural_memory=None) -> SimulationResult:
        context = context or {}
        sid = str(uuid.uuid4())[:8]
        q_emb = self.embed_fn(query)
        steps = []
        risks = []
        confidence = 0.3

        if ontology:
            similar = ontology.search(q_emb, top_k=5)
            if similar:
                best = similar[0]
                steps.append(SimulatedStep(
                    id=str(uuid.uuid4())[:8],
                    description=f"Related entity: {best.name}",
                    order=1, expected_outcome=best.description[:80],
                    confidence=best.confidence,
                ))
                confidence = best.confidence

        if knowledge_graph:
            similar = knowledge_graph.search(q_emb, top_k=5)
            if similar:
                for n in similar[:3]:
                    edges = knowledge_graph.get_edges(n.id)
                    for e in edges[:2]:
                        target = knowledge_graph.nodes.get(
                            e.target_id if e.source_id == n.id else e.source_id,
                        )
                        if target:
                            steps.append(SimulatedStep(
                                id=str(uuid.uuid4())[:8],
                                description=f"Relational: {n.label} → {e.relation_type} → {target.label}",
                                order=len(steps) + 1,
                                expected_outcome=f"{target.label} via {e.relation_type}",
                                confidence=e.confidence * e.weight,
                            ))
                confidence = max(confidence, float(np.mean(
                    [n.confidence for n in similar[:3]],
                )))

        result = SimulationResult(
            id=sid, simulation_type=SimulationType.PREDICTIVE.value,
            scenario=query[:100], steps=steps,
            final_outcome=f"Prediction based on {len(steps)} relational paths",
            overall_confidence=confidence, predicted_utility=confidence * 0.8,
            risks=risks, status=SimulationStatus.COMPLETED.value,
        )
        self.results.append(result)
        if len(self.results) > 500:
            self.results = self.results[-200:]
        return result

    def simulate_what_if(self, scenario: str, changes: Dict[str, Any],
                          ontology=None, knowledge_graph=None) -> SimulationResult:
        sid = str(uuid.uuid4())[:8]
        steps = []
        q_emb = self.embed_fn(scenario)

        if knowledge_graph:
            similar = knowledge_graph.search(q_emb, top_k=10)
            for n in similar[:5]:
                changed = False
                for key, val in changes.items():
                    if key.lower() in n.label.lower():
                        changed = True
                        break
                if changed:
                    edges = knowledge_graph.get_edges(n.id)
                    for e in edges[:2]:
                        target = knowledge_graph.nodes.get(
                            e.target_id if e.source_id == n.id else e.source_id,
                        )
                        if target:
                            steps.append(SimulatedStep(
                                id=str(uuid.uuid4())[:8],
                                description=f"Changed: {n.label} → {e.relation_type} → {target.label}",
                                order=len(steps) + 1,
                                expected_outcome=f"Impact on {target.label}",
                                confidence=e.confidence * 0.6,
                            ))

        result = SimulationResult(
            id=sid, simulation_type=SimulationType.WHAT_IF.value,
            scenario=scenario[:100], steps=steps,
            final_outcome=f"What-if simulation with {len(changes)} changes",
            overall_confidence=float(np.mean([s.confidence for s in steps])) if steps else 0.3,
            predicted_utility=0.5, status=SimulationStatus.COMPLETED.value,
            metadata={"changes": changes},
        )
        self.results.append(result)
        return result

    def record_accuracy(self, simulation_id: str, actual_outcome: str,
                         success: bool) -> Optional[float]:
        for r in self.results:
            if r.id == simulation_id:
                r.accuracy = 1.0 if success else 0.0
                r.metadata["actual_outcome"] = actual_outcome
                self._accuracy_history.append(r.accuracy)
                if len(self._accuracy_history) > 100:
                    self._accuracy_history = self._accuracy_history[-50:]
                return r.accuracy
        return None

    def get_simulation(self, sim_id: str) -> Optional[SimulationResult]:
        for r in self.results:
            if r.id == sim_id:
                return r
        return None

    def get_counterfactuals(self, limit: int = 20) -> List[Counterfactual]:
        sorted_cf = sorted(
            self.counterfactuals, key=lambda c: c.timestamp, reverse=True,
        )
        return sorted_cf[:limit]

    def get_statistics(self) -> Dict:
        types = {}
        for r in self.results:
            types[r.simulation_type] = types.get(r.simulation_type, 0) + 1
        return {
            "total_simulations": len(self.results),
            "simulation_types": types,
            "total_counterfactuals": len(self.counterfactuals),
            "avg_confidence": round(
                float(np.mean([r.overall_confidence for r in self.results])), 3
            ) if self.results else 0,
            "avg_accuracy": round(
                float(np.mean(self._accuracy_history)), 3
            ) if self._accuracy_history else None,
            "recent": [r.to_dict() for r in
                       sorted(self.results, key=lambda x: x.created_at, reverse=True)[:10]],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
