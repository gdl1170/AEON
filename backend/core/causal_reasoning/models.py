from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class CausalDomain(str, Enum):
    EARTH_SCIENCE = "earth_science"
    PHYSICS = "physics"
    BIOLOGY = "biology"
    TECHNOLOGY = "technology"
    SOCIAL = "social"
    ECONOMICS = "economics"
    MEDICINE = "medicine"
    PSYCHOLOGY = "psychology"
    GENERAL = "general"
    UNKNOWN = "unknown"


@dataclass
class DomainResult:
    domain: str = "unknown"
    confidence: float = 0.0
    concepts: List[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class CausalRelation:
    cause: str
    mechanism: str
    effect: str
    confidence: float = 0.5
    evidence: str = ""
    source: str = "builtin"
    domain: str = "general"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cause": self.cause,
            "mechanism": self.mechanism,
            "effect": self.effect,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "source": self.source,
            "domain": self.domain,
        }


@dataclass
class CausalGraph:
    nodes: List[str] = field(default_factory=list)
    edges: List[CausalRelation] = field(default_factory=list)

    def add_relation(self, rel: CausalRelation) -> None:
        for n in (rel.cause, rel.effect):
            if n not in self.nodes:
                self.nodes.append(n)
        self.edges.append(rel)

    def find_path(self, source: str, target: str) -> List[CausalRelation]:
        visited = set()
        path: List[CausalRelation] = []

        def dfs(current: str) -> bool:
            if current == target:
                return True
            visited.add(current)
            for e in self.edges:
                if e.cause == current and e.effect not in visited:
                    path.append(e)
                    if dfs(e.effect):
                        return True
                    path.pop()
            return False

        dfs(source)
        return path

    def find_upstream(self, node: str) -> List[CausalRelation]:
        return [e for e in self.edges if e.effect == node]

    def find_downstream(self, node: str) -> List[CausalRelation]:
        return [e for e in self.edges if e.cause == node]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": self.nodes,
            "edges": [e.to_dict() for e in self.edges],
        }


class CausalVerification(str, Enum):
    CONFIRMED = "confirmed"
    PLAUSIBLE = "plausible"
    SPECULATIVE = "speculative"
    CONTRADICTION = "contradiction"
    INSUFFICIENT = "insufficient"


@dataclass
class CausalReasoningStep:
    premise: str
    inference: str
    confidence: float = 0.5


@dataclass
class CausalReasoningTrace:
    query: str = ""
    domain: str = "unknown"
    premises: List[str] = field(default_factory=list)
    intermediate_steps: List[CausalReasoningStep] = field(default_factory=list)
    conclusion: Optional[str] = None
    confidence: float = 0.0
    verification: CausalVerification = CausalVerification.INSUFFICIENT
    status: str = "insufficient_causal_evidence"
    reason: str = ""
    causal_chain: List[str] = field(default_factory=list)
    duration_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "domain": self.domain,
            "premises": self.premises,
            "intermediate_steps": [
                {"premise": s.premise, "inference": s.inference, "confidence": s.confidence}
                for s in self.intermediate_steps
            ],
            "conclusion": self.conclusion,
            "confidence": self.confidence,
            "verification": self.verification.value,
            "status": self.status,
            "reason": self.reason,
            "causal_chain": self.causal_chain,
            "duration_ms": self.duration_ms,
        }


@dataclass
class CausalExplanation:
    question: str
    domain_identified: str
    evidence_used: List[str] = field(default_factory=list)
    causal_chain: List[str] = field(default_factory=list)
    rejected_knowledge: List[str] = field(default_factory=list)
    confidence: float = 0.0
    uncertainty: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "domain_identified": self.domain_identified,
            "evidence_used": self.evidence_used,
            "causal_chain": self.causal_chain,
            "rejected_knowledge": self.rejected_knowledge,
            "confidence": self.confidence,
            "uncertainty": self.uncertainty,
        }
