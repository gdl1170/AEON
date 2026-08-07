from __future__ import annotations

import pytest

from aeon_core.cognitive_object import CognitiveObject, ObjectType, SourceInfo
from aeon_core.ethics.ethical_core import EthicalCore, EthicalPrinciple, EthicalVerdict


class TestEthicalCore:
    def test_approve_simple(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input", timestamp=1000.0),
            confidence=0.5,
        )
        approved, reason = ec.approve("create", obj)
        assert approved is True

    def test_block_high_confidence_create(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.99,
        )
        approved, reason = ec.approve("create", obj)
        assert approved is False

    def test_block_due_to_unknown_source(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="unknown"),
            confidence=0.5,
        )
        approved, reason = ec.approve("create", obj)
        assert approved is False

    def test_block_high_importance_delete(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.5,
            importance=0.8,
        )
        approved, reason = ec.approve("delete", obj)
        assert approved is False

    def test_allow_low_importance_delete(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.3,
            importance=0.2,
            access_count=1,
        )
        approved, reason = ec.approve("delete", obj)
        assert approved is True

    def test_block_self_reference(self):
        ec = EthicalCore()
        from aeon_core.cognitive_object import Relation
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.5,
        )
        obj.relations.append(Relation(predicate="is_a", target_id=obj.id, confidence=0.9))
        approved, reason = ec.approve("create", obj)
        assert approved is False

    def test_evaluate_returns_verdict(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.99,
        )
        verdict = ec.evaluate("create", obj)
        assert isinstance(verdict, EthicalVerdict)
        assert verdict.approved is False
        assert verdict.principle == EthicalPrinciple.TRUTH_SEEKING

    def test_get_log(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input"),
            confidence=0.5,
        )
        ec.approve("create", obj)
        log = ec.get_log()
        assert len(log) == 1
        assert log[0]["action"] == "create"

    def test_get_statistics(self):
        ec = EthicalCore()
        obj = CognitiveObject(
            concept="test",
            type=ObjectType.CONCEPT,
            source=SourceInfo(origin="text_input", timestamp=1000.0),
            confidence=0.5,
        )
        ec.approve("create", obj)
        stats = ec.get_statistics()
        assert stats["total_evaluations"] == 1
        assert stats["blocked"] == 0
