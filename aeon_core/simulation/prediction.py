from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional

from .scenario import Scenario, RealityStatus


@dataclass
class PredictionProposal:
    proposal_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    scenario_id: str = ""
    predictions: list[dict] = field(default_factory=list)
    probability: float = 0.5
    confidence: float = 0.5
    source: str = "neural"
    timestamp: float = field(default_factory=time.time)
    validated: bool = False

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "scenario_id": self.scenario_id,
            "predictions": self.predictions,
            "probability": self.probability,
            "confidence": self.confidence,
            "source": self.source,
            "timestamp": self.timestamp,
            "validated": self.validated,
        }


@dataclass
class SimulationResult:
    result_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    scenario: Optional[Scenario] = None
    predicted_changes: list[dict] = field(default_factory=list)
    overall_confidence: float = 0.5
    coherence_score: float = 1.0
    plausibility_score: float = 0.5
    conflicts: list[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    proposal: Optional[PredictionProposal] = None

    def to_dict(self) -> dict:
        return {
            "result_id": self.result_id,
            "scenario_id": self.scenario.scenario_id if self.scenario else "",
            "predicted_changes": self.predicted_changes,
            "overall_confidence": self.overall_confidence,
            "coherence_score": self.coherence_score,
            "plausibility_score": self.plausibility_score,
            "conflicts": self.conflicts,
            "timestamp": self.timestamp,
        }

    def summary(self) -> str:
        lines = [f"SimulationResult: {self.result_id[:8]}",
                 f"Scenario: {self.scenario.label if self.scenario else 'N/A'}",
                 f"Confidenza: {self.overall_confidence:.2f}",
                 f"Coerenza: {self.coherence_score:.2f}",
                 f"Plausibilità: {self.plausibility_score:.2f}"]
        if self.predicted_changes:
            lines.append(f"Cambiamenti previsti: {len(self.predicted_changes)}")
            for c in self.predicted_changes[:3]:
                if isinstance(c, dict):
                    lines.append(f"  {c.get('effect', c.get('description', '?'))}: delta={c.get('delta', 0):.3f}")
        if self.conflicts:
            lines.append(f"Conflitti: {len(self.conflicts)}")
        return "\n".join(lines)


class PredictionHistory:

    def __init__(self):
        self.predictions: list[PredictionProposal] = []
        self.results: list[SimulationResult] = []
        self.max_history: int = 100

    def add_proposal(self, proposal: PredictionProposal):
        self.predictions.append(proposal)
        if len(self.predictions) > self.max_history:
            self.predictions.pop(0)

    def add_result(self, result: SimulationResult):
        self.results.append(result)
        if len(self.results) > self.max_history:
            self.results.pop(0)

    def accuracy(self) -> float:
        if not self.results:
            return 0.0
        validated = [r for r in self.results if r.overall_confidence > 0.6]
        return len(validated) / max(len(self.results), 1)

    def stats(self) -> dict:
        return {
            "total_predictions": len(self.predictions),
            "total_results": len(self.results),
            "accuracy": self.accuracy(),
            "avg_confidence": (
                sum(r.overall_confidence for r in self.results) / max(len(self.results), 1)
            ),
        }
