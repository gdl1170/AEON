from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ReasoningStep:
    description: str = ""
    source: str = ""
    confidence: float = 0.0
    concepts_used: List[str] = field(default_factory=list)
    memories_used: List[str] = field(default_factory=list)


@dataclass
class Explanation:
    conclusion: str = ""
    confidence: float = 0.0
    steps: List[ReasoningStep] = field(default_factory=list)
    concepts_used: List[str] = field(default_factory=list)
    relevant_memories: List[str] = field(default_factory=list)
    reasoning_applied: List[str] = field(default_factory=list)
    alternatives: List[str] = field(default_factory=list)
    uncertainty_areas: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "confidence": round(self.confidence, 3),
            "steps": [
                {
                    "description": s.description,
                    "source": s.source,
                    "confidence": round(s.confidence, 3),
                    "concepts_used": s.concepts_used,
                    "memories_used": s.memories_used[:3],
                }
                for s in self.steps
            ],
            "concepts_used": self.concepts_used,
            "relevant_memories": self.relevant_memories[:5],
            "reasoning_applied": self.reasoning_applied,
            "alternatives": self.alternatives,
            "uncertainty_areas": self.uncertainty_areas,
        }


class ExplanationEngine:
    def __init__(self) -> None:
        self.explanation_history: List[Explanation] = []
        self.reasoning_templates: Dict[str, str] = {
            "deductive": "Applied deductive reasoning from general principles to specific case",
            "inductive": "Inferred general pattern from specific observations",
            "abductive": "Reasoned backwards from effect to most likely cause",
            "analogical": "Mapped knowledge from similar known domain",
            "causal": "Traced causal chain from cause to effect",
            "simulation": "Ran mental simulation to predict outcome",
            "comparative": "Compared alternatives across relevant dimensions",
        }

    def build_explanation(
        self,
        conclusion: str,
        confidence: float = 0.0,
        concepts_used: Optional[List[str]] = None,
        relevant_memories: Optional[List[str]] = None,
        reasoning_types: Optional[List[str]] = None,
        alternatives: Optional[List[str]] = None,
        uncertainty_areas: Optional[List[str]] = None,
    ) -> Explanation:

        steps: List[ReasoningStep] = []
        for rt in (reasoning_types or []):
            template = self.reasoning_templates.get(rt, f"Applied {rt} reasoning")
            steps.append(ReasoningStep(
                description=template,
                source=rt,
                confidence=confidence * 0.9,
                concepts_used=concepts_used or [],
                memories_used=(relevant_memories or [])[:2],
            ))

        explanation = Explanation(
            conclusion=conclusion,
            confidence=confidence,
            steps=steps,
            concepts_used=concepts_used or [],
            relevant_memories=relevant_memories or [],
            reasoning_applied=reasoning_types or [],
            alternatives=alternatives or [],
            uncertainty_areas=uncertainty_areas or [],
        )

        self.explanation_history.append(explanation)
        if len(self.explanation_history) > 100:
            self.explanation_history = self.explanation_history[-50:]

        return explanation

    def explain_last(self) -> Optional[Explanation]:
        if self.explanation_history:
            return self.explanation_history[-1]
        return None

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_explanations": len(self.explanation_history),
            "last_explanation": self.explanation_history[-1].to_dict() if self.explanation_history else None,
            "available_reasoning": list(self.reasoning_templates.keys()),
        }

    def reset(self) -> None:
        self.explanation_history.clear()
