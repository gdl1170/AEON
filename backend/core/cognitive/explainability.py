from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.cognitive.confidence_engine import ConfidenceBreakdown
from core.cognitive.response_modes import ResponseMode, ResponseModeResult

log = logging.getLogger("aeon")


@dataclass
class ExplanationMetadata:
    confidence: float = 0.0
    confidence_breakdown: Dict[str, float] = field(default_factory=dict)
    response_mode: str = ""
    semantic_similarity: float = 0.0
    memory_coverage: float = 0.0
    neuron_agreement: float = 0.0
    knowledge_sources: int = 0
    reasoning_depth: str = "None"
    source_details: List[Dict[str, Any]] = field(default_factory=list)
    reasoning_steps: List[str] = field(default_factory=list)
    knowledge_gaps: List[str] = field(default_factory=list)
    pipeline_summary: List[str] = field(default_factory=list)
    response_latency_ms: float = 0.0
    timestamp: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "confidence": round(self.confidence, 4),
            "confidence_breakdown": self.confidence_breakdown,
            "response_mode": self.response_mode,
            "semantic_similarity": round(self.semantic_similarity, 4),
            "memory_coverage": round(self.memory_coverage, 4),
            "neuron_agreement": round(self.neuron_agreement, 4),
            "knowledge_sources": self.knowledge_sources,
            "reasoning_depth": self.reasoning_depth,
            "source_details": self.source_details[:5],
            "reasoning_steps": self.reasoning_steps[:5],
            "knowledge_gaps": self.knowledge_gaps[:5],
            "pipeline_summary": self.pipeline_summary,
            "response_latency_ms": round(self.response_latency_ms, 1),
            "timestamp": self.timestamp,
        }

    def to_user_friendly(self) -> str:
        lines = [
            f"Confidence: {self.confidence:.0%}",
            "",
            f"Semantic similarity: {self.semantic_similarity:.0%}",
            f"Memory coverage: {self.memory_coverage:.0%}",
            f"Neuron agreement: {self.neuron_agreement:.0%}",
            f"Knowledge sources: {self.knowledge_sources}",
            f"Reasoning depth: {self.reasoning_depth}",
            "",
        ]

        if self.confidence_breakdown:
            lines.append("Factor breakdown:")
            for k, v in self.confidence_breakdown.items():
                if k in ("overall", "component_scores", "weights_used"):
                    continue
                lines.append(f"  {k}: {v:.0%}")
            lines.append("")

        if self.knowledge_gaps:
            lines.append("Knowledge gaps:")
            for gap in self.knowledge_gaps[:3]:
                lines.append(f"  - {gap}")
            lines.append("")

        if self.reasoning_steps:
            lines.append("Reasoning process:")
            for step in self.reasoning_steps[:3]:
                lines.append(f"  {step}")

        return "\n".join(lines)


class ExplainabilityEngine:
    """Generates explainable AI metadata for every response.

    Attaches transparent, interpretable metadata showing:
    - Why the confidence is high or low
    - Which sources contributed
    - What the reasoning process was
    - What knowledge gaps exist
    """

    def build(
        self,
        breakdown: ConfidenceBreakdown,
        mode_result: ResponseModeResult,
        memory_items: Optional[List[Any]] = None,
        reasoning_output: Optional[Any] = None,
        pipeline_steps: Optional[List[str]] = None,
        knowledge_gaps: Optional[List[str]] = None,
        start_time: Optional[float] = None,
    ) -> ExplanationMetadata:
        meta = ExplanationMetadata()
        meta.timestamp = time.time()

        if start_time:
            meta.response_latency_ms = (time.time() - start_time) * 1000

        meta.confidence = breakdown.overall
        meta.confidence_breakdown = breakdown.to_dict()
        meta.response_mode = mode_result.mode.value

        meta.semantic_similarity = breakdown.semantic_similarity
        meta.memory_coverage = breakdown.context_coverage
        meta.neuron_agreement = breakdown.neuron_agreement

        meta.knowledge_sources = len(memory_items) if memory_items else 0

        if reasoning_output is not None:
            conclusion = str(getattr(reasoning_output, 'conclusion', ''))
            if len(conclusion) > 100:
                meta.reasoning_depth = "High"
            elif len(conclusion) > 50:
                meta.reasoning_depth = "Medium"
            else:
                meta.reasoning_depth = "Low"
        else:
            meta.reasoning_depth = "None"

        if memory_items:
            for item in memory_items[:5]:
                meta.source_details.append({
                    "content_preview": str(getattr(item, 'content', ''))[:100],
                    "confidence": round(safe_confidence(getattr(item, 'confidence', 0.5)), 4),
                    "source": getattr(item, 'source', 'unknown'),
                    "verified": getattr(item, 'verified', False),
                })

        meta.reasoning_steps = self._build_reasoning_steps(
            mode_result, breakdown, reasoning_output
        )
        meta.knowledge_gaps = knowledge_gaps or []
        meta.pipeline_summary = pipeline_steps or []

        return meta

    def _build_reasoning_steps(
        self,
        mode_result: ResponseModeResult,
        breakdown: ConfidenceBreakdown,
        reasoning_output: Optional[Any],
    ) -> List[str]:
        steps = []

        steps.append(f"Response mode: {mode_result.mode.value}")

        if breakdown.semantic_similarity > 0.7:
            steps.append("High semantic similarity to retrieved knowledge")
        elif breakdown.semantic_similarity > 0.4:
            steps.append("Moderate semantic similarity to retrieved knowledge")
        elif breakdown.semantic_similarity > 0.1:
            steps.append("Low semantic similarity — partial match")
        else:
            steps.append("Very low semantic similarity — weak match")

        if breakdown.neuron_agreement > 0.7:
            steps.append("Strong neuron consensus on interpretation")
        elif breakdown.neuron_agreement > 0.4:
            steps.append("Moderate neuron agreement")
        else:
            steps.append("Low neuron agreement — diverse interpretations")

        if breakdown.source_count > 0.7:
            steps.append("Multiple knowledge sources available")
        elif breakdown.source_count > 0.3:
            steps.append("Limited knowledge sources")
        else:
            steps.append("Very few knowledge sources")

        if reasoning_output is not None:
            conclusion = str(getattr(reasoning_output, 'conclusion', ''))
            if conclusion:
                steps.append(f"Reasoning produced conclusion ({len(conclusion)} chars)")

        return steps


def safe_confidence(value: Any) -> float:
    if value is None:
        return 0.5
    try:
        f = float(value)
        if f != f or f == float('inf') or f == float('-inf'):
            return 0.5
        return max(0.0, min(1.0, f))
    except (TypeError, ValueError):
        return 0.5
