from __future__ import annotations

import pytest

from aeon_core.cognitive_object import (
    CognitiveObject,
    ObjectType,
    Relation,
)
from aeon_core.reasoning.inference_engine import (
    AnalogicalReasoningRule,
    ContradictionRule,
    InductiveReasoningRule,
    InferenceEngine,
    IsATransitiveRule,
    PropertyInheritanceRule,
)


class TestIsATransitiveRule:
    def test_simple_transitivity(self):
        rule = IsATransitiveRule()
        acqua = CognitiveObject(
            concept="acqua", type=ObjectType.CONCEPT,
            relations=[Relation(predicate="is_a", target_id="liquido_id", confidence=0.9)],
        )
        liquido = CognitiveObject(
            id="liquido_id", concept="liquido", type=ObjectType.CONCEPT,
            relations=[Relation(predicate="is_a", target_id="sostanza_id", confidence=0.8)],
        )
        sostanza = CognitiveObject(
            id="sostanza_id", concept="sostanza", type=ObjectType.CONCEPT,
        )
        deductions = rule.apply([acqua, liquido, sostanza])
        assert len(deductions) > 0

    def test_no_cycle(self):
        rule = IsATransitiveRule()
        a = CognitiveObject(
            concept="a", type=ObjectType.CONCEPT,
            relations=[Relation(predicate="is_a", target_id="b", confidence=0.9)],
        )
        b_obj = CognitiveObject(
            id="b", concept="b", type=ObjectType.CONCEPT,
            relations=[Relation(predicate="is_a", target_id="a", confidence=0.9)],
        )
        deductions = rule.apply([a, b_obj])
        assert isinstance(deductions, list)


class TestPropertyInheritanceRule:
    def test_inheritance(self):
        rule = PropertyInheritanceRule()
        parent = CognitiveObject(
            id="liquido_id", concept="liquido", type=ObjectType.CONCEPT,
        )
        child = CognitiveObject(
            concept="acqua", type=ObjectType.CONCEPT,
            relations=[Relation(predicate="is_a", target_id="liquido_id", confidence=0.9)],
        )
        fact = CognitiveObject(
            concept="liquido_boiling",
            type=ObjectType.FACT,
            properties={"subject": "liquido", "predicate": "boiling_point", "value": 100},
            relations=[Relation(predicate="property_of", target_id="liquido_id", confidence=0.8)],
            confidence=0.8,
        )
        deductions = rule.apply([parent, child, fact])
        assert isinstance(deductions, list)


class TestContradictionRule:
    def test_same_predicate_different_values(self):
        rule = ContradictionRule()
        a = CognitiveObject(
            concept="test_bp",
            type=ObjectType.FACT,
            properties={"subject": "test", "predicate": "boiling_point", "value": 100},
            confidence=0.8,
        )
        b = CognitiveObject(
            concept="test_bp2",
            type=ObjectType.FACT,
            properties={"subject": "test", "predicate": "boiling_point", "value": 90},
            confidence=0.7,
        )
        deductions = rule.apply([a, b])
        assert len(deductions) == 1

    def test_no_contradiction(self):
        rule = ContradictionRule()
        a = CognitiveObject(
            concept="test_bp",
            type=ObjectType.FACT,
            properties={"subject": "test", "predicate": "boiling_point", "value": 100},
            confidence=0.8,
        )
        b = CognitiveObject(
            concept="test_fp",
            type=ObjectType.FACT,
            properties={"subject": "test", "predicate": "freezing_point", "value": 0},
            confidence=0.7,
        )
        deductions = rule.apply([a, b])
        assert len(deductions) == 0


class TestInferenceEngine:
    def test_deduce(self):
        engine = InferenceEngine()
        acqua = CognitiveObject(
            concept="acqua", type=ObjectType.CONCEPT,
            relations=[Relation(predicate="is_a", target_id="liquido_id", confidence=0.9)],
        )
        liquido = CognitiveObject(
            id="liquido_id", concept="liquido", type=ObjectType.CONCEPT,
        )
        deductions = engine.deduce([acqua, liquido])
        assert isinstance(deductions, list)

    def test_validate_deduction(self):
        engine = InferenceEngine()
        deduction = CognitiveObject(concept="test_deduction", type=ObjectType.DEDUCTION)
        premises = [
            CognitiveObject(concept="a", type=ObjectType.CONCEPT, confidence=0.8),
            CognitiveObject(concept="b", type=ObjectType.CONCEPT, confidence=0.9),
        ]
        confidence = engine.validate_deduction(deduction, premises)
        assert confidence == pytest.approx(0.72)

    def test_validate_deduction_empty(self):
        engine = InferenceEngine()
        deduction = CognitiveObject(concept="test_deduction", type=ObjectType.DEDUCTION)
        confidence = engine.validate_deduction(deduction, [])
        assert confidence == 0.0


class TestInductiveReasoningRule:
    def test_generalization(self):
        rule = InductiveReasoningRule()
        cat1 = CognitiveObject(concept="gatto", type=ObjectType.CONCEPT,
                               properties={"animale": True, "mammifero": True})
        cat2 = CognitiveObject(concept="cane", type=ObjectType.CONCEPT,
                               properties={"animale": True, "mammifero": True})
        deductions = rule.apply([cat1, cat2])
        assert isinstance(deductions, list)
        assert len(deductions) > 0

    def test_no_generalization_single_instance(self):
        rule = InductiveReasoningRule()
        cat1 = CognitiveObject(concept="gatto", type=ObjectType.CONCEPT,
                               properties={"animale": True})
        deductions = rule.apply([cat1])
        assert deductions == []


class TestAnalogicalReasoningRule:
    def test_analogy(self):
        rule = AnalogicalReasoningRule()
        a = CognitiveObject(concept="ala", type=ObjectType.CONCEPT,
                            properties={"funzione": "volare", "materiale": "piuma"})
        b = CognitiveObject(concept="ala_aereo", type=ObjectType.CONCEPT,
                            properties={"funzione": "volare", "materiale": "alluminio"})
        deductions = rule.apply([a, b])
        assert isinstance(deductions, list)
        assert len(deductions) > 0

    def test_no_analogy_few_common_properties(self):
        rule = AnalogicalReasoningRule()
        a = CognitiveObject(concept="ala", type=ObjectType.CONCEPT,
                            properties={"funzione": "volare"})
        b = CognitiveObject(concept="ala_aereo", type=ObjectType.CONCEPT,
                            properties={"materiale": "alluminio"})
        deductions = rule.apply([a, b])
        assert deductions == []
