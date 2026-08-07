from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class IntentType(str, Enum):
    KNOWLEDGE_EXPLANATION = "KNOWLEDGE_EXPLANATION"
    KNOWLEDGE_LIST = "KNOWLEDGE_LIST"
    KNOWLEDGE_COUNT = "KNOWLEDGE_COUNT"
    KNOWLEDGE_INVENTORY = "KNOWLEDGE_INVENTORY"
    FACT_LOOKUP = "FACT_LOOKUP"
    COMPARISON = "COMPARISON"
    CAUSAL_REASONING = "CAUSAL_REASONING"
    DEDUCTION = "DEDUCTION"
    SIMULATION = "SIMULATION"
    HYPOTHESIS_GENERATION = "HYPOTHESIS_GENERATION"
    LEARNING_REQUEST = "LEARNING_REQUEST"
    GENERAL = "GENERAL"


@dataclass
class IntentResult:
    intent: IntentType = IntentType.GENERAL
    entities: List[str] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)
    operation: str = ""
    requires_reasoning: bool = False
    requires_simulation: bool = False
    requires_learning: bool = False
    requires_memory: bool = True
    confidence: float = 0.0
    complexity: float = 0.0
    raw_query: str = ""


@dataclass
class NormalizedQuery:
    original_query: str = ""
    normalized_query: str = ""
    intent: str = ""
    operation: str = ""
    entities: List[str] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)
    search_terms: List[str] = field(default_factory=list)
    excluded_terms: List[str] = field(default_factory=list)
    linguistic_operators: List[str] = field(default_factory=list)
    query_plan: Optional[SemanticQueryPlan] = None


@dataclass
class SemanticQueryPlan:
    subject: str = ""
    target_entity: str = ""
    operation: str = ""
    relation: str = ""
    expected_result_type: str = ""
    target_type: str = ""
