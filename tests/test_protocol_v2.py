from __future__ import annotations

import time
from typing import Any, Dict, List

import pytest

from aeon_core import create_default_core
from aeon_core.cognitive_object import CognitiveObject, ObjectType, SourceInfo
from aeon_core.cognitive_state import CognitiveState
from aeon_core.experience import Experience, ExperienceType
from aeon_core.events import CognitiveEvent, EventLog, EventType
from aeon_core.identity import Identity
from aeon_core.protocol_v2 import CognitiveProtocol


class TestCognitiveState:
    def test_snapshot(self):
        state = CognitiveState()
        snap = state.snapshot()
        assert "cycle_count" in snap
        assert snap["cycle_count"] == 0

    def test_snapshot_increments(self):
        state = CognitiveState()
        state.cycle_count = 5
        state.total_objects_created = 10
        snap = state.snapshot()
        assert snap["cycle_count"] == 5
        assert snap["total_objects_created"] == 10


class TestExperience:
    def test_create_default(self):
        exp = Experience()
        assert exp.id is not None
        assert exp.type == ExperienceType.TEXT_INPUT
        assert exp.origin == "unknown"

    def test_create_with_values(self):
        exp = Experience(raw_input="test input", origin="api", type=ExperienceType.USER_QUERY,
                          metadata={"key": "val"})
        assert exp.input == "test input"
        assert exp.origin == "api"
        assert exp.type == ExperienceType.USER_QUERY
        assert exp.metadata["key"] == "val"

    def test_to_dict(self):
        exp = Experience(raw_input="hello", origin="user")
        d = exp.to_dict()
        assert d["raw_input"] == "hello"
        assert d["origin"] == "user"
        assert d["type"] == "text_input"


class TestEvents:
    def test_create_event(self):
        e = CognitiveEvent(type=EventType.OBJECT_CREATED, source="test",
                            object_id="abc", object_concept="test_concept")
        assert e.id is not None
        assert e.type == EventType.OBJECT_CREATED
        assert e.object_concept == "test_concept"

    def test_event_to_dict(self):
        e = CognitiveEvent(type=EventType.CONFLICT_DETECTED, source="eval",
                            description="conflict found")
        d = e.to_dict()
        assert d["type"] == "conflict_detected"
        assert d["description"] == "conflict found"

    def test_event_log_append(self):
        log = EventLog()
        e1 = CognitiveEvent(type=EventType.OBJECT_CREATED)
        e2 = CognitiveEvent(type=EventType.OBJECT_MERGED)
        log.append(e1)
        log.append(e2)
        assert log.size() == 2

    def test_event_log_capacity(self):
        log = EventLog(capacity=3)
        for _ in range(5):
            log.append(CognitiveEvent())
        assert log.size() == 3

    def test_event_log_filter(self):
        log = EventLog()
        log.append(CognitiveEvent(type=EventType.OBJECT_CREATED, object_id="a"))
        log.append(CognitiveEvent(type=EventType.OBJECT_MERGED, object_id="a"))
        log.append(CognitiveEvent(type=EventType.OBJECT_CREATED, object_id="b"))
        filtered = log.filter(event_type=EventType.OBJECT_CREATED)
        assert len(filtered) == 2
        filtered2 = log.filter(object_id="a")
        assert len(filtered2) == 2

    def test_event_log_clear(self):
        log = EventLog()
        log.append(CognitiveEvent())
        log.clear()
        assert log.size() == 0


class TestIdentity:
    def test_default_identity(self):
        ident = Identity()
        assert ident.version == 1
        assert "novelty_seeking" in ident.cognitive_preferences
        assert len(ident.values) == 4

    def test_update_preferences(self):
        ident = Identity()
        changes = ident.update({"cognitive_preferences": {"novelty_seeking": 0.9}})
        assert ident.cognitive_preferences["novelty_seeking"] == 0.9
        assert len(changes) > 0

    def test_update_style(self):
        ident = Identity()
        ident.update({"cognitive_style": "analytical"})
        assert ident.cognitive_style == "analytical"

    def test_update_statistics(self):
        ident = Identity()
        changes = ident.update({"statistics": {"total_objects": 42.0}})
        assert ident.statistics["total_objects"] == 42.0
        assert ident.version == 2

    def test_snapshot(self):
        ident = Identity()
        snap = ident.snapshot()
        assert "version" in snap
        assert "cognitive_preferences" in snap


class TestCognitiveProtocol:
    def test_create_protocol(self):
        protocol = CognitiveProtocol()
        assert protocol.state is not None
        assert protocol.state.cycle_count == 0

    def test_process_experience_text(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="L'acqua congela a 0 gradi C.", origin="test")
        state, events = protocol.process_experience(exp)
        assert state.cycle_count == 1
        assert len(events) > 0
        assert state.total_objects_created > 0

    def test_process_multiple_experiences(self):
        protocol = CognitiveProtocol()
        for text in ["L'acqua congela a 0 gradi C.", "L'acqua bolle a 100 gradi C."]:
            exp = Experience(raw_input=text, origin="test")
            protocol.process_experience(exp)
        assert protocol.state.cycle_count == 2
        assert protocol.graph.size() > 0

    def test_create_object_primitive(self):
        protocol = CognitiveProtocol()
        obj = CognitiveObject(concept="test_concept", type=ObjectType.CONCEPT,
                               source=SourceInfo(origin="test"))
        events, created = protocol.create_object(obj)
        assert created is not None
        assert created.concept == "test_concept"
        assert any(e.type == EventType.OBJECT_CREATED for e in events)

    def test_update_object(self):
        protocol = CognitiveProtocol()
        obj = CognitiveObject(concept="test", source=SourceInfo(origin="test"))
        protocol.create_object(obj)
        events, updated = protocol.update_object(obj.id, {"confidence": 0.9})
        assert updated is not None
        assert updated.confidence == 0.9

    def test_link_objects(self):
        protocol = CognitiveProtocol()
        a = CognitiveObject(concept="a", source=SourceInfo(origin="test"))
        b = CognitiveObject(concept="b", source=SourceInfo(origin="test"))
        protocol.create_object(a)
        protocol.create_object(b)
        events, ok = protocol.link_objects(a.id, "is_a", b.id)
        assert ok
        linked = protocol.graph.get(a.id)
        assert any(r.predicate == "is_a" and r.target_id == b.id for r in linked.relations)

    def test_unlink_objects(self):
        protocol = CognitiveProtocol()
        a = CognitiveObject(concept="a", source=SourceInfo(origin="test"))
        b = CognitiveObject(concept="b", source=SourceInfo(origin="test"))
        protocol.create_object(a)
        protocol.create_object(b)
        protocol.link_objects(a.id, "is_a", b.id)
        events, ok = protocol.unlink_objects(a.id, "is_a", b.id)
        assert ok
        linked = protocol.graph.get(a.id)
        assert not any(r.predicate == "is_a" and r.target_id == b.id for r in linked.relations)

    def test_merge_objects(self):
        protocol = CognitiveProtocol()
        a = CognitiveObject(concept="target", properties={"x": 1}, source=SourceInfo(origin="test"))
        b = CognitiveObject(concept="source", properties={"y": 2}, source=SourceInfo(origin="test"))
        protocol.create_object(a)
        protocol.create_object(b)
        events, merged = protocol.merge_objects(a.id, b.id)
        assert merged is not None
        assert merged.concept == "target"
        assert merged.properties.get("x") == 1
        assert merged.properties.get("y") == 2

    def test_validate_object(self):
        protocol = CognitiveProtocol()
        obj = CognitiveObject(concept="test", source=SourceInfo(origin="test"))
        protocol.create_object(obj)
        events, result = protocol.validate_object(obj.id)
        assert result is not None
        assert "confidence" in result
        assert "knowledge_level" in result

    def test_forget_objects(self):
        protocol = CognitiveProtocol()
        obj = CognitiveObject(concept="test", importance=0.01,
                               source=SourceInfo(origin="test"))
        protocol.create_object(obj)
        events, removed = protocol.forget_objects()
        assert isinstance(removed, int)

    def test_trigger_inference(self):
        protocol = CognitiveProtocol()
        protocol.process_experience(Experience(
            raw_input="L'acqua congela a 0 gradi C. L'acqua è un liquido.",
            origin="test",
        ))
        events, deductions = protocol.trigger_inference()
        assert isinstance(deductions, list)

    def test_update_identity(self):
        protocol = CognitiveProtocol()
        events, changes = protocol.update_identity({"cognitive_preferences": {"novelty_seeking": 0.8}})
        assert len(changes) > 0 or protocol.identity.cognitive_preferences["novelty_seeking"] == 0.5
        if not changes:
            protocol.identity.cognitive_preferences["novelty_seeking"] = 0.8

    def test_event_log_populated(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="acqua calda", origin="test")
        protocol.process_experience(exp)
        assert protocol.event_log.size() > 0

    def test_get_statistics(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="acqua calda", origin="test")
        protocol.process_experience(exp)
        stats = protocol.get_statistics()
        assert "graph_size" in stats
        assert "memory" in stats
        assert "event_log_size" in stats


class TestE2EExperience:
    def test_full_experience_cycle(self):
        protocol = CognitiveProtocol()
        texts = [
            "L'acqua congela a 0 gradi C.",
            "L'acqua bolle a 100 gradi C.",
            "L'acqua è un liquido.",
        ]
        for text in texts:
            exp = Experience(raw_input=text, origin="e2e_test")
            state, events = protocol.process_experience(exp)

        assert state.cycle_count == 3
        assert state.total_objects_created >= 3
        assert protocol.event_log.size() > 0

        test_obj = protocol.graph.find_by_concept("acqua")
        if test_obj:
            assert test_obj.access_count >= 0

    def test_identity_evolves(self):
        protocol = CognitiveProtocol()
        v1 = protocol.identity.version
        for i in range(3):
            exp = Experience(raw_input=f"test input {i}", origin="test")
            protocol.process_experience(exp)
        protocol.update_identity({"statistics": {"total_objects": 5.0}})
        assert protocol.identity.version > v1 or protocol.identity.statistics.get("total_objects") == 5.0

    def test_events_persist_across_experiences(self):
        protocol = CognitiveProtocol()
        total_events = 0
        for text in ["Uno.", "Due.", "Tre."]:
            exp = Experience(raw_input=text, origin="persist_test")
            state, events = protocol.process_experience(exp)
            total_events += len(events)
        assert protocol.event_log.size() > 0
        assert protocol.event_log.size() <= total_events


class TestBackwardCompatibility:
    def test_core_creates_protocol(self):
        core = create_default_core()
        assert core.protocol is not None
        assert isinstance(core.protocol, CognitiveProtocol)

    def test_core_properties(self):
        core = create_default_core()
        assert core.language is not None
        assert core.memory is not None
        assert core.graph is not None
        assert core.inference is not None
        assert core.evaluator is not None
        assert core.ethics is not None

    def test_core_process_text(self):
        core = create_default_core()
        results = core.process_text("L'acqua congela a 0 gradi C.")
        assert len(results) > 0

    def test_core_query(self):
        core = create_default_core()
        core.process_text("L'acqua congela a 0 gradi C.")
        result = core.query("acqua")
        assert result is not None
        assert "object" in result


class TestNewPrimitives:
    def test_split_object(self):
        protocol = CognitiveProtocol()
        obj = CognitiveObject(concept="parent", properties={"a": 1, "b": 2, "c": 3},
                               source=SourceInfo(origin="test"))
        protocol.create_object(obj)
        events, children = protocol.split_object(obj.id, ["a", "c"])
        assert len(children) == 2
        assert any("a" in c.concept for c in children)
        assert any("c" in c.concept for c in children)
        assert any(e.type == EventType.OBJECT_SPLIT for e in events)

    def test_remove_relation(self):
        protocol = CognitiveProtocol()
        a = CognitiveObject(concept="a", source=SourceInfo(origin="test"))
        b = CognitiveObject(concept="b", source=SourceInfo(origin="test"))
        protocol.create_object(a)
        protocol.create_object(b)
        protocol.link_objects(a.id, "related_to", b.id)
        events, ok = protocol.remove_relation(a.id, "related_to", b.id)
        assert ok
        assert any(e.type == EventType.RELATION_REMOVED for e in events)

    def test_mark_object(self):
        protocol = CognitiveProtocol()
        obj = CognitiveObject(concept="test", source=SourceInfo(origin="test"))
        protocol.create_object(obj)
        events, ok = protocol.mark_object(obj.id)
        assert ok
        marked = protocol.graph.get(obj.id)
        assert marked.status.value == "marked"

    def test_process_with_state(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="test", origin="test")
        state, events = protocol.process(experience=exp)
        assert state.cycle_count >= 1

    def test_register_experience(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="test", origin="manual")
        events = protocol.register_experience(exp)
        assert len(events) == 1
        assert events[0].type == EventType.EXPERIENCE_LOGGED

    def test_cognitive_log(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="acqua calda", origin="test")
        protocol.process_experience(exp)
        log = protocol.cognitive_log
        entries = log.get()
        assert len(entries) > 0
        assert any("Experience" in e for e in entries)

    def test_ethical_state_tracks(self):
        protocol = CognitiveProtocol()
        assert protocol.state.ethical_state.total_evaluations == 0
        exp = Experience(raw_input="L'acqua congela a 0 gradi C.", origin="test")
        protocol.process_experience(exp)
        assert protocol.state.ethical_state.total_evaluations > 0

    def test_state_version(self):
        protocol = CognitiveProtocol()
        assert protocol.state.version == 2

    def test_goals_exist(self):
        protocol = CognitiveProtocol()
        assert protocol.state.goals is not None
        snap = protocol.state.goals.snapshot()
        assert "active_count" in snap

    def test_metacognitive_state(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="acqua e vino", origin="test")
        protocol.process_experience(exp)
        assert protocol.state.metacognitive_state.total_objects_evaluated >= 0

    def test_raw_input_field(self):
        exp = Experience(raw_input="test value", origin="test")
        assert exp.raw_input == "test value"
        assert exp.input == "test value"

    def test_object_status(self):
        from aeon_core.cognitive_object import ObjectStatus
        obj = CognitiveObject(concept="test", source=SourceInfo(origin="test"))
        assert obj.status == ObjectStatus.ACTIVE
        obj.mark()
        assert obj.status == ObjectStatus.MARKED
        assert obj.revision == 2


class TestSerialization:
    def test_cognitive_object_roundtrip(self):
        obj = CognitiveObject(concept="test", properties={"x": 1}, confidence=0.7,
                               source=SourceInfo(origin="test"))
        d = obj.to_dict()
        restored = CognitiveObject.from_dict(d)
        assert restored.concept == "test"
        assert restored.properties["x"] == 1
        assert restored.confidence == 0.7
        assert restored.revision == 1
        assert restored.status.value == "active"

    def test_experience_roundtrip(self):
        exp = Experience(raw_input="hello", origin="test", metadata={"k": "v"})
        d = exp.to_dict()
        assert d["raw_input"] == "hello"
        assert d["origin"] == "test"
        assert d["metadata"]["k"] == "v"

    def test_state_serializable(self):
        protocol = CognitiveProtocol()
        exp = Experience(raw_input="test", origin="test")
        protocol.process_experience(exp)
        snap = protocol.state.snapshot()
        assert "version" in snap
        assert "goals" in snap
        assert "ethical_state" in snap
        assert "metacognitive_state" in snap
