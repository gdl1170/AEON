from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional

import numpy as np


class DecisionStatus(str, Enum):
    PENDING = "pending"
    EXECUTED = "executed"
    FAILED = "failed"
    SUPERSEDED = "superseded"


@dataclass
class DecisionOption:
    id: str
    description: str
    expected_utility: float
    confidence: float
    risks: List[str] = field(default_factory=list)
    requirements: List[str] = field(default_factory=list)
    predicted_outcomes: Dict = field(default_factory=dict)
    value_scores: Dict = field(default_factory=dict)
    # criteri di selezione (spec Prompt 5): efficacia, rischio, costo,
    # affidabilità, probabilità di successo — tutti normalizzati in [0,1]
    effectiveness: float = 0.5
    risk: float = 0.0
    cost: float = 0.0
    reliability: float = 0.5
    success_probability: float = 0.5

    def __post_init__(self) -> None:
        for name in ("expected_utility", "confidence", "effectiveness",
                     "risk", "cost", "reliability", "success_probability"):
            value = float(getattr(self, name))
            setattr(self, name, max(0.0, min(1.0, value)))

    def composite_score(self) -> float:
        """Selezione multi-criterio: beneficia di efficacia/affidabilità/
        probabilità di successo, penalizza rischio e costo."""
        score = (
            0.35 * self.effectiveness
            + 0.25 * self.reliability
            + 0.20 * self.success_probability
            - 0.10 * self.risk
            - 0.10 * self.cost
        )
        return round(max(0.0, min(1.0, score)), 3)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "description": self.description[:80],
            "utility": round(self.expected_utility, 3),
            "confidence": round(self.confidence, 3),
            "risks": self.risks[:3],
            "efficacia": round(self.effectiveness, 3),
            "rischio": round(self.risk, 3),
            "costo": round(self.cost, 3),
            "affidabilita": round(self.reliability, 3),
            "probabilita_successo": round(self.success_probability, 3),
            "score": self.composite_score(),
        }


@dataclass
class Decision:
    id: str
    context: str
    selected_option: str
    alternatives: List[str]
    confidence: float
    status: str = DecisionStatus.PENDING.value
    timestamp: float = field(default_factory=time.time)
    outcome: Optional[float] = None
    duration: float = 0.0
    reasoning_trace: List[str] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "context": self.context[:80],
            "selected": (self.selected_option[:8] if len(self.selected_option) > 8 else self.selected_option),
            "alternatives": len(self.alternatives),
            "confidence": round(self.confidence, 3), "status": self.status,
            "outcome": round(self.outcome, 3) if self.outcome is not None else None,
        }


class ExecutiveDecisionEngine:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.decisions: List[Decision] = []
        self._options_cache: Dict[str, DecisionOption] = {}

    def evaluate_options(self, context: str, options: List[Dict],
                          value_system=None, ontology=None,
                          knowledge_graph=None) -> List[DecisionOption]:
        evaluated = []
        q_emb = self.embed_fn(context)

        for opt in options:
            oid = str(uuid.uuid4())[:8]
            utility = opt.get("base_utility", 0.5)
            confidence = opt.get("confidence", 0.5)
            risks = list(opt.get("risks", []))
            effectiveness = opt.get("efficacia", opt.get("effectiveness", utility))
            risk = opt.get("rischio", opt.get("risk", 0.0))
            cost = opt.get("costo", opt.get("cost", 0.0))
            reliability = opt.get("affidabilita", opt.get("reliability", confidence))
            success = opt.get("probabilita_successo",
                              opt.get("success_probability", 0.5))

            if value_system:
                value_scores = {
                    "truth": 0.7, "utility": utility,
                    "coherence": 0.6, "novelty": 0.4,
                }
                eval_result = value_system.evaluate(value_scores)
                utility = utility * 0.5 + eval_result["overall"] * 0.5

            if ontology:
                similar = ontology.search(q_emb, top_k=3)
                if similar:
                    confidence = min(1.0, confidence + float(np.mean([n.confidence for n in similar])) * 0.2)

            option = DecisionOption(
                id=oid, description=opt.get("description", ""),
                expected_utility=utility, confidence=confidence,
                risks=risks, requirements=opt.get("requirements", []),
                predicted_outcomes=opt.get("outcomes", {}),
                value_scores=value_scores if value_system else {},
                effectiveness=effectiveness, risk=risk, cost=cost,
                reliability=reliability, success_probability=success,
            )
            evaluated.append(option)
            self._options_cache[oid] = option

        evaluated.sort(key=lambda o: o.composite_score(), reverse=True)
        return evaluated

    def decide(self, context: str, options: List[DecisionOption],
               rationale: str = "") -> Decision:
        did = str(uuid.uuid4())[:8]
        if not options:
            return Decision(
                id=did, context=context, selected_option="none",
                alternatives=[], confidence=0.0,
                reasoning_trace=["No options available"],
            )

        best = options[0]
        alt_ids = [o.id for o in options[1:]]

        decision = Decision(
            id=did, context=context, selected_option=best.id,
            alternatives=alt_ids,
            confidence=best.confidence * best.composite_score(),
            reasoning_trace=[
                f"Evaluated {len(options)} options",
                f"Best: {best.description[:50]} (score={best.composite_score():.2f})",
                f"criteri: efficacia={best.effectiveness:.2f}, rischio={best.risk:.2f}, "
                f"costo={best.cost:.2f}, affidabilita={best.reliability:.2f}, "
                f"p_successo={best.success_probability:.2f}",
                rationale or "No explicit rationale",
            ],
        )
        self.decisions.append(decision)
        if len(self.decisions) > 500:
            self.decisions = self.decisions[-200:]
        return decision

    def record_outcome(self, decision_id: str, outcome: float) -> bool:
        for d in self.decisions:
            if d.id == decision_id:
                d.outcome = outcome
                d.status = DecisionStatus.EXECUTED.value
                return True
        return False

    def get_statistics(self) -> Dict:
        confidences = [d.confidence for d in self.decisions]
        outcomes = [d.outcome for d in self.decisions if d.outcome is not None]
        statuses = {s: len([d for d in self.decisions if d.status == s])
                    for s in {d.status for d in self.decisions}}
        recent = sorted(self.decisions, key=lambda x: x.timestamp, reverse=True)[:10]
        return {
            "total_decisions": len(self.decisions),
            "avg_confidence": round(float(np.mean(confidences)), 3) if confidences else 0,
            "avg_outcome": round(float(np.mean(outcomes)), 3) if outcomes else None,
            "statuses": statuses,
            "recent": [d.to_dict() for d in recent],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
