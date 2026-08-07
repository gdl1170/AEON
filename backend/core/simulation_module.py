from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from models.state import SimulationResult


class SimulationModule:
    def __init__(self, memory: EvolutionaryMemory, embed_fn=None) -> None:
        self.memory = memory
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.simulation_history: List[SimulationResult] = []
        self.total_simulations: int = 0

    def simulate(self, hypothesis: str, context: Optional[List[str]] = None) -> SimulationResult:
        self.total_simulations += 1
        hyp_emb = self.embed_fn(hypothesis)
        items = self.memory.retrieve(hyp_emb, top_k=8)

        if context:
            ctx_embs = [self.embed_fn(c) for c in context]
        else:
            ctx_embs = []

        supporting_evidence = 0
        contradicting_evidence = 0
        relevant_items = []

        for item in items:
            if item.confidence > 0.5:
                supporting_evidence += 1
                relevant_items.append(item)
            elif item.confidence < 0.3:
                contradicting_evidence += 1

        total_evidence = supporting_evidence + contradicting_evidence
        if total_evidence > 0:
            confidence = supporting_evidence / total_evidence
        else:
            confidence = 0.3

        if supporting_evidence > contradicting_evidence:
            predicted_outcome = f"Likely positive: hypothesis supported by {supporting_evidence} knowledge items"
            risk_score = max(0.1, 1.0 - confidence)
        elif contradicting_evidence > supporting_evidence:
            predicted_outcome = f"Likely negative: hypothesis contradicted by {contradicting_evidence} items"
            risk_score = min(0.9, confidence + 0.3)
        else:
            predicted_outcome = "Uncertain: insufficient evidence for prediction"
            risk_score = 0.6

        estimated_impact = confidence * (1.0 + len(relevant_items) * 0.1) / 3.0

        alternative_outcomes = []
        if supporting_evidence > 0:
            alternative_outcomes.append("Alternative: hypothesis may hold under different conditions")
        if contradicting_evidence > 0:
            alternative_outcomes.append("Alternative: existing counter-evidence may be context-dependent")
        if not alternative_outcomes:
            alternative_outcomes.append("Alternative: acquire more knowledge to generate alternatives")

        result = SimulationResult(
            hypothesis=hypothesis[:200],
            predicted_outcome=predicted_outcome,
            confidence=min(0.95, confidence),
            estimated_impact=min(1.0, estimated_impact),
            risk_score=min(1.0, risk_score),
            alternative_outcomes=alternative_outcomes,
        )
        self.simulation_history.append(result)
        if len(self.simulation_history) > 200:
            self.simulation_history = self.simulation_history[-100:]
        return result

    def simulate_change(self, module_name: str, proposed_change: str,
                        current_state: Dict[str, Any]) -> SimulationResult:
        hypothesis = f"If {module_name} changes: {proposed_change}"
        context_items = [
            f"Module: {module_name}",
            f"Current: {str(current_state)[:200]}",
        ]
        result = self.simulate(hypothesis, context=context_items)

        impact_adjustment = current_state.get("stability", 0.5)
        result.estimated_impact *= (1.0 - impact_adjustment * 0.3)
        result.risk_score *= (1.0 + impact_adjustment * 0.2)
        return result

    def evaluate_decision(self, options: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        evaluated = []
        for option in options:
            description = option.get("description", "Unknown option")
            sim = self.simulate(description)
            evaluated.append({
                "option": description[:100],
                "simulation": {
                    "confidence": sim.confidence,
                    "predicted_outcome": sim.predicted_outcome,
                    "estimated_impact": sim.estimated_impact,
                    "risk_score": sim.risk_score,
                },
                "score": sim.confidence * (1.0 - sim.risk_score) * (1.0 + sim.estimated_impact),
            })
        evaluated.sort(key=lambda x: x["score"], reverse=True)
        return evaluated

    def get_state(self) -> Dict[str, Any]:
        recent = self.simulation_history[-10:] if self.simulation_history else []
        return {
            "total_simulations": self.total_simulations,
            "recent_simulations": [
                {"hypothesis": r.hypothesis[:80], "confidence": r.confidence,
                 "estimated_impact": r.estimated_impact, "risk_score": r.risk_score}
                for r in recent
            ],
        }
