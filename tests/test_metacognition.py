from __future__ import annotations

import time

import pytest

from aeon_core.cognitive_object import CognitiveObject, ObjectType, SourceInfo, EvolutionEvent, Relation
from aeon_core.metacognition.evaluator import MetacognitiveEvaluator


class TestMetacognitiveEvaluator:
    def test_evaluate_concept(self):
        evaluator = MetacognitiveEvaluator()
        obj = CognitiveObject(
            concept="acqua",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input", timestamp=time.time()),
            confidence=0.6,
            properties={"formula": "H2O"},
            relations=[Relation(predicate="is_a", target_id="liquido", confidence=0.9)],
        )
        result = evaluator.evaluate(obj)
        assert "confidence" in result
        assert "importance" in result
        assert "knowledge_level" in result
        assert result["confidence"] >= 0.0

    def test_evaluate_high_confidence(self):
        evaluator = MetacognitiveEvaluator()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="verified_knowledge", timestamp=time.time()),
            confidence=0.9,
            properties={"key": "value"},
            relations=[Relation(predicate="is_a", target_id="other", confidence=0.9)],
            access_count=10,
        )
        result = evaluator.evaluate(obj)
        assert result["confidence"] > 0.5

    def test_knowledge_level_hypothesis(self):
        evaluator = MetacognitiveEvaluator()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.HYPOTHESIS,
            source=SourceInfo(origin="text_input"),
            confidence=0.3,
        )
        result = evaluator.evaluate(obj)
        assert result["knowledge_level"] == "inferred" or result["knowledge_level"] == "hypothesis"

    def test_detect_conflicts(self):
        evaluator = MetacognitiveEvaluator()
        a = CognitiveObject(
            concept="a_boiling",
            type=ObjectType.FACT,
            properties={"subject": "a", "predicate": "boiling_point", "value": 100},
            confidence=0.8,
        )
        b = CognitiveObject(
            concept="a_boiling2",
            type=ObjectType.FACT,
            properties={"subject": "a", "predicate": "boiling_point", "value": 90},
            confidence=0.7,
        )
        conflicts = evaluator.detect_conflicts([a, b])
        assert len(conflicts) == 1

    def test_assess_gaps(self):
        evaluator = MetacognitiveEvaluator()
        obj = CognitiveObject(concept="acqua", type=ObjectType.CONCEPT)
        gaps = evaluator._assess_gaps(obj)
        assert len(gaps) >= 2

    def test_get_history(self):
        evaluator = MetacognitiveEvaluator()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.5,
        )
        evaluator.evaluate(obj)
        history = evaluator.get_history()
        assert len(history) == 1
        assert history[0]["concept"] == "test"
