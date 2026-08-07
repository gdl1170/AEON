from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .cognitive_event import CognitiveEvent
from .cognitive_event_types import ErrorEventType


@dataclass
class EthicalVerdict:
    approved: bool = True
    score: float = 1.0
    warnings: List[str] = field(default_factory=list)
    severity: str = "info"


@dataclass
class EthicalEvaluationResult:
    verdicts: List[EthicalVerdict] = field(default_factory=list)
    events: List[CognitiveEvent] = field(default_factory=list)
    approved_count: int = 0
    blocked_count: int = 0
    overall_score: float = 1.0


class EthicalEvaluator:
    def __init__(self):
        self.blocked_domains: List[str] = []
        self.blocked_keywords: List[str] = []
        self.max_concepts_per_import: int = 5000
        self.confidence_threshold: float = 0.1

    def evaluate_events(self, events: List[CognitiveEvent], domain: str = "general") -> EthicalEvaluationResult:
        result = EthicalEvaluationResult()

        if domain in self.blocked_domains:
            result.overall_score = 0.0
            result.verdicts.append(EthicalVerdict(
                approved=False, score=0.0, severity="block",
                warnings=[f"Dominio bloccato: {domain}"],
            ))
            return result

        for event in events:
            verdict = self._evaluate_single(event)
            result.verdicts.append(verdict)
            if verdict.approved:
                result.approved_count += 1
            else:
                result.blocked_count += 1
                if verdict.severity == "block":
                    result.overall_score = min(result.overall_score, 0.0)

        if result.approved_count > 0 and result.blocked_count == 0:
            result.overall_score = 1.0
        elif result.approved_count > 0:
            ratio = result.approved_count / max(len(events), 1)
            result.overall_score = max(0.1, ratio)

        return result

    def _evaluate_single(self, event: CognitiveEvent) -> EthicalVerdict:
        for keyword in self.blocked_keywords:
            if keyword.lower() in event.content.lower() or keyword.lower() in event.input.lower():
                return EthicalVerdict(
                    approved=False, score=0.0, severity="block",
                    warnings=[f"Contenuto bloccato: {keyword}"],
                )

        if event.confidence < self.confidence_threshold:
            return EthicalVerdict(
                approved=True, score=0.3, severity="warning",
                warnings=[f"Confidenza troppo bassa: {event.confidence:.2f}"],
            )

        return EthicalVerdict(approved=True, score=event.confidence)

    def filter_events(self, events: List[CognitiveEvent],
                       result: EthicalEvaluationResult) -> List[CognitiveEvent]:
        filtered = []
        for i, event in enumerate(events):
            if i < len(result.verdicts) and result.verdicts[i].approved:
                filtered.append(event)
            elif i >= len(result.verdicts):
                filtered.append(event)
        return filtered
