from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import CognitiveKnowledgeState

log = logging.getLogger("aeon")


class ReflectionEngine:
    """Pre-answer reflection layer:

    Memory Retrieval → Reasoning → Reflection → Response

    Validates readiness by checking sources, conflicts, confidence, and assumptions.
    """

    CONFIDENCE_THRESHOLD = 0.3
    ANSWER_ALLOWED_MIN_CONFIDENCE = 0.25

    def __init__(self, memory=None, knowledge_validation=None, truth_engine=None, sufficiency_engine=None):
        self._memory = memory
        self._knowledge_validation = knowledge_validation
        self._truth_engine = truth_engine
        self._sufficiency_engine = sufficiency_engine

    def reflect(
        self,
        question: str,
        embedding: np.ndarray,
        candidate_answer: str,
        confidence: float,
        doubt: float,
        reasoning_output=None,
        memory_items: Optional[List] = None,
    ) -> Dict[str, Any]:
        """Perform reflection before answering. Returns readiness assessment."""

        warnings: List[str] = []
        missing_info: List[str] = []

        question_understood = self._check_question_understanding(question, embedding)
        if not question_understood:
            warnings.append("question not fully understood")

        source_check = self._check_sources(memory_items)
        if not source_check["has_sources"]:
            warnings.append("no sources available")
        elif source_check["low_reliability"]:
            warnings.append("sources have low reliability")

        validation_check = self._check_knowledge_validation(candidate_answer, embedding)
        if not validation_check["validated"]:
            if validation_check["conflict_detected"]:
                warnings.append("knowledge conflict detected")
            if validation_check["confidence_low"]:
                warnings.append("confidence below threshold")

        conflict_check = self._check_conflicts(candidate_answer, embedding)
        if conflict_check["has_conflicts"]:
            warnings.append(f"conflict: {conflict_check['description']}")

        if doubt > 0.5:
            warnings.append("high doubt in evaluation")
            missing_info.append("additional evidence needed to reduce doubt")

        if not memory_items or len(memory_items) == 0:
            missing_info.append("no direct memory matches — answer may be generative")
        elif memory_items and memory_items[0].confidence < 0.5:
            missing_info.append("best memory match has low confidence")

        assumption_check = self._check_assumptions(candidate_answer)
        warnings.extend(assumption_check["assumptions"])

        sufficiency_check = self._check_sufficiency(question, embedding, memory_items)
        if not sufficiency_check["sufficient"]:
            missing_info.extend(sufficiency_check["missing"])

        knowledge_state = self._determine_knowledge_state(confidence, validation_check, conflict_check, sufficiency_check)
        answer_allowed = self._is_answer_allowed(
            confidence=confidence,
            has_sources=source_check["has_sources"],
            validated=validation_check["validated"],
            no_conflict=not conflict_check["has_conflicts"],
            sufficient=sufficiency_check["sufficient"],
        )

        return {
            "question_understood": question_understood,
            "knowledge_sufficient": sufficiency_check["sufficient"],
            "contradictions": conflict_check["has_conflicts"],
            "confidence": round(confidence, 4),
            "answer_allowed": answer_allowed,
            "ready_to_answer": answer_allowed,
            "warnings": warnings,
            "missing_information": missing_info,
            "source_check": source_check,
            "validation_check": validation_check,
            "conflict_check": conflict_check,
            "sufficiency_check": sufficiency_check,
            "assumptions": assumption_check["assumptions"],
            "knowledge_state": knowledge_state,
        }

    def _check_question_understanding(self, question: str, embedding: np.ndarray) -> bool:
        if not question or len(question.strip()) < 3:
            return False
        if embedding is None or (hasattr(embedding, 'size') and embedding.size == 0):
            return False
        return True

    def _check_sources(self, memory_items: Optional[List]) -> Dict[str, Any]:
        result = {"has_sources": False, "low_reliability": False, "sources": []}
        if not memory_items:
            return result
        result["has_sources"] = True
        for item in memory_items:
            reliability = item.confidence if hasattr(item, 'confidence') else 0.5
            result["sources"].append({
                "id": getattr(item, 'id', ''),
                "source": getattr(item, 'source', ''),
                "reliability": reliability,
            })
            if reliability < 0.3:
                result["low_reliability"] = True
        return result

    def _check_knowledge_validation(self, candidate_answer: str, embedding: np.ndarray) -> Dict[str, Any]:
        result = {"validated": True, "conflict_detected": False, "confidence_low": False}
        if not self._knowledge_validation:
            return result
        try:
            validation = self._knowledge_validation.validate(candidate_answer, embedding)
            if hasattr(validation, 'is_valid') and not validation.is_valid:
                result["validated"] = False
            if hasattr(validation, 'confidence') and validation.confidence < 0.3:
                result["confidence_low"] = True
                result["validated"] = False
        except Exception:
            pass
        return result

    def _check_conflicts(self, candidate_answer: str, embedding: np.ndarray) -> Dict[str, Any]:
        result = {"has_conflicts": False, "description": ""}
        if not self._truth_engine:
            return result
        try:
            truth = self._truth_engine.get_truth(candidate_answer[:100])
            if truth and truth.refutations > truth.confirmations:
                result["has_conflicts"] = True
                result["description"] = "existing evidence refutes the candidate answer"
        except Exception:
            pass
        return result

    def _check_sufficiency(self, question: str, embedding: np.ndarray, memory_items: Optional[List]) -> Dict[str, Any]:
        result = {"sufficient": True, "missing": []}
        if self._sufficiency_engine:
            try:
                eval_result = self._sufficiency_engine.evaluate(question, embedding)
                result["sufficient"] = eval_result["knowledge_available"]
                result["missing"] = eval_result["missing_information"]
            except Exception:
                pass
        return result

    def _check_assumptions(self, candidate_answer: str) -> Dict[str, List[str]]:
        assumptions: List[str] = []
        speculative_indicators = ["probably", "likely", "maybe", "perhaps", "could be", "might"]
        for indicator in speculative_indicators:
            if indicator in candidate_answer.lower():
                assumptions.append(f"answer contains speculation marker: '{indicator}'")
                break
        if len(candidate_answer) < 20:
            assumptions.append("answer is too short for reliable validation")
        return {"assumptions": assumptions}

    def _determine_knowledge_state(
        self,
        confidence: float,
        validation_check: Dict[str, Any],
        conflict_check: Dict[str, Any],
        sufficiency_check: Dict[str, Any],
    ) -> str:
        if conflict_check["has_conflicts"]:
            return "observation"
        if validation_check.get("validated", False) and confidence >= 0.7 and sufficiency_check["sufficient"]:
            return "validated"
        if confidence >= 0.4:
            return "hypothesis"
        return "observation"

    def _is_answer_allowed(
        self,
        confidence: float,
        has_sources: bool,
        validated: bool,
        no_conflict: bool,
        sufficient: bool,
    ) -> bool:
        if confidence < self.ANSWER_ALLOWED_MIN_CONFIDENCE:
            return False
        if not no_conflict:
            return False
        if sufficient:
            return True
        if has_sources and confidence >= self.CONFIDENCE_THRESHOLD:
            return True
        return False

    def get_state(self) -> Dict[str, Any]:
        return {"ready": True}
