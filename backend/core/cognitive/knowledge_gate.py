"""Knowledge Availability Gate: checks evidence availability before inference.

Before running the full cognitive pipeline, determines:
- Are there memory items?
- Is there an internal source? (self-query)
- What type of knowledge is available?
- Should we skip external memory and use self-knowledge?
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class KnowledgeSource(Enum):
    SELF = "self"
    MEMORY = "memory"
    REASONING = "reasoning"
    HYBRID = "hybrid"
    NONE = "none"


@dataclass
class GateResult:
    has_evidence: bool
    has_self_knowledge: bool
    source_type: KnowledgeSource
    memory_item_count: int
    confidence_ceiling: float
    skip_external_memory: bool
    reasoning: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "has_evidence": self.has_evidence,
            "has_self_knowledge": self.has_self_knowledge,
            "source_type": self.source_type.value,
            "memory_item_count": self.memory_item_count,
            "confidence_ceiling": self.confidence_ceiling,
            "skip_external_memory": self.skip_external_memory,
            "reasoning": self.reasoning,
        }


class KnowledgeAvailabilityGate:
    """Evaluates what knowledge is available before inference."""

    SELF_CONFIDENCE_CEILING = 0.95
    NO_EVIDENCE_CEILING = 0.15
    WEAK_EVIDENCE_CEILING = 0.45

    def evaluate(
        self,
        memory_items: Optional[List[Any]] = None,
        is_self_query: bool = False,
        self_knowledge_response: Optional[Any] = None,
        reasoning_available: bool = False,
    ) -> GateResult:
        mem_count = len(memory_items) if memory_items else 0
        has_evidence = mem_count > 0
        has_self = is_self_query and self_knowledge_response is not None

        if has_self:
            return GateResult(
                has_evidence=has_evidence,
                has_self_knowledge=True,
                source_type=KnowledgeSource.SELF,
                memory_item_count=mem_count,
                confidence_ceiling=self.SELF_CONFIDENCE_CEILING,
                skip_external_memory=True,
                reasoning=f"Self-knowledge available, skipping external memory ({mem_count} items ignored)",
            )

        if not has_evidence and not reasoning_available:
            return GateResult(
                has_evidence=False,
                has_self_knowledge=False,
                source_type=KnowledgeSource.NONE,
                memory_item_count=0,
                confidence_ceiling=self.NO_EVIDENCE_CEILING,
                skip_external_memory=False,
                reasoning="No evidence available, confidence capped at 15%",
            )

        if not has_evidence and reasoning_available:
            return GateResult(
                has_evidence=False,
                has_self_knowledge=False,
                source_type=KnowledgeSource.REASONING,
                memory_item_count=0,
                confidence_ceiling=self.WEAK_EVIDENCE_CEILING,
                skip_external_memory=False,
                reasoning="Reasoning available but no direct evidence, confidence capped at 45%",
            )

        if has_evidence and mem_count <= 2:
            return GateResult(
                has_evidence=True,
                has_self_knowledge=False,
                source_type=KnowledgeSource.MEMORY,
                memory_item_count=mem_count,
                confidence_ceiling=self.WEAK_EVIDENCE_CEILING,
                skip_external_memory=False,
                reasoning=f"Weak evidence ({mem_count} items), confidence capped at 45%",
            )

        return GateResult(
            has_evidence=True,
            has_self_knowledge=False,
            source_type=KnowledgeSource.MEMORY,
            memory_item_count=mem_count,
            confidence_ceiling=1.0,
            skip_external_memory=False,
            reasoning=f"Sufficient evidence ({mem_count} items), full confidence allowed",
        )
