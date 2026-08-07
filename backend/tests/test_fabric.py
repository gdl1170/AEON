from __future__ import annotations

import time
from core.cognitive_fabric import CognitiveExecutionFabric, FabricEventBus, CSMS
from core.cognitive_fabric_models import (
    CognitiveFabricEvent, CognitiveSnapshot, ModuleProposal, ConflictRecord,
    EventPriority, ModuleStatus,
)


def test_fabric_creation():
    f = CognitiveExecutionFabric(max_events=100, max_workers=2)
    assert f.get_module_ids() == []
    assert not f.get_status()["running"]


def test_event_bus_publish():
    bus = FabricEventBus(max_events=100)
    e = CognitiveFabricEvent(
        event_id="e1", timestamp=time.time(),
        source_module="test", target_module=None,
        event_type="test_type", priority=EventPriority.NORMAL,
        correlation_id=None, before_state={}, proposed_state={},
        confidence=1.0,
    )
    eid = bus.publish(e)
    assert bus.get_statistics()["total_events"] == 1
    assert bus.get_statistics()["event_types"]["test_type"] == 1


def test_event_bus_query():
    bus = FabricEventBus(max_events=100)
    for i in range(5):
        e = CognitiveFabricEvent(
            event_id=f"e{i}", timestamp=float(i),
            source_module="src", target_module=None,
            event_type="t", priority=EventPriority.NORMAL,
            correlation_id=None, before_state={}, proposed_state={},
            confidence=1.0,
        )
        bus.publish(e)
    q = bus.query(since=2.0, limit=10)
    assert len(q) == 3
    q2 = bus.query(event_type="nonexistent")
    assert len(q2) == 0


def test_csms_receive_proposal():
    csms = CSMS(FabricEventBus())
    p = ModuleProposal(
        module_id="m1", event_type="propose",
        target_state_key="key1", proposed_value="val1",
        confidence=0.9, priority=EventPriority.HIGH,
    )
    ok, conflict = csms.receive_proposal(p)
    assert ok
    assert conflict is None
    assert csms.get_state_key("key1") == "val1"


def test_csms_conflict_resolution():
    csms = CSMS(FabricEventBus())
    p1 = ModuleProposal(
        module_id="m1", event_type="propose",
        target_state_key="key", proposed_value="A",
        confidence=0.9, priority=EventPriority.HIGH,
    )
    p2 = ModuleProposal(
        module_id="m2", event_type="propose",
        target_state_key="key", proposed_value="B",
        confidence=0.5, priority=EventPriority.LOW,
    )
    ok1, _ = csms.receive_proposal(p1)
    assert ok1
    ok2, conflict = csms.receive_proposal(p2)
    assert conflict is not None
    assert conflict.resolved
    assert conflict.state_key == "key"


def test_csms_create_snapshot():
    csms = CSMS(FabricEventBus())
    csms.set_state("a", 1)
    s1 = csms.create_snapshot()
    assert s1.cycle == 1
    assert s1.parent_id is None
    assert s1.state["a"] == 1
    csms.set_state("b", 2)
    s2 = csms.create_snapshot()
    assert s2.cycle == 2
    assert s2.parent_id == s1.snapshot_id
    assert s2.state["a"] == 1
    assert s2.state["b"] == 2


def test_fabric_snapshot_chain():
    f = CognitiveExecutionFabric()
    s1 = f.create_snapshot()
    assert s1.parent_id is None
    f.csms.set_state("x", 10)
    s2 = f.create_snapshot()
    assert s2.parent_id == s1.snapshot_id
    assert s2.state["x"] == 10
    snapshots = f.get_snapshots(limit=10)
    assert len(snapshots) == 2


def test_fabric_event_publication():
    f = CognitiveExecutionFabric()
    bus = f.event_bus
    e = CognitiveFabricEvent(
        event_id="e1", timestamp=time.time(),
        source_module="src", target_module="dst",
        event_type="custom", priority=EventPriority.CRITICAL,
        correlation_id="corr1", before_state={}, proposed_state={"k": "v"},
        confidence=0.95, metadata={"origin": "test"},
    )
    eid = bus.publish(e)
    events = bus.query(limit=10)
    assert len(events) == 1
    assert events[0].priority == EventPriority.CRITICAL
    assert events[0].metadata["origin"] == "test"


def test_event_to_dict():
    e = CognitiveFabricEvent(
        event_id="test12345678", timestamp=1000.0,
        source_module="test", target_module=None,
        event_type="type_a", priority=EventPriority.HIGH,
        correlation_id="corr12345678", before_state={}, proposed_state={},
        confidence=0.85, metadata={"key": "val"},
    )
    d = e.to_dict()
    assert d["event_id"] == "test1234"
    assert d["priority"] == 2
    assert d["confidence"] == 0.85


def test_proposal_to_dict():
    p = ModuleProposal(
        module_id="mod", event_type="propose",
        target_state_key="key", proposed_value=42,
        confidence=0.75, priority=EventPriority.NORMAL,
        evidence=["e1", "e2"], reasoning="because",
    )
    d = p.to_dict()
    assert d["module_id"] == "mod"
    assert d["evidence_count"] == 2
    assert d["confidence"] == 0.75


def test_snapshot_with_multiple_state_keys():
    csms = CSMS(FabricEventBus())
    csms.set_state("neurons", 100)
    csms.set_state("connections", 500)
    csms.set_state("confidence", 0.85)
    s = csms.create_snapshot()
    assert s.state["neurons"] == 100
    assert s.state["connections"] == 500
    assert s.state["confidence"] == 0.85
    assert len(s.state) == 3


def test_conflict_record_storage():
    csms = CSMS(FabricEventBus())
    p1 = ModuleProposal("m1", "prop", "shared_key", 1, 0.9, EventPriority.HIGH)
    p2 = ModuleProposal("m2", "prop", "shared_key", 2, 0.6, EventPriority.LOW)
    csms.receive_proposal(p1)
    csms.receive_proposal(p2)
    conflicts = csms.get_conflicts()
    assert len(conflicts) == 1
    assert conflicts[0].resolution.value == "highest_confidence"


def test_fabric_get_state():
    f = CognitiveExecutionFabric()
    f.csms.set_state("key1", "val1")
    f.csms.set_state("key2", 42)
    state = f.get_state()
    assert state["key1"] == "val1"
    assert state["key2"] == 42


def test_fabric_scheduler_register():
    f = CognitiveExecutionFabric()
    def handler(payload):
        return {"confidence": 0.8}
    f.scheduler.register_module("test_mod", handler, budget=0.5)
    metrics = f.scheduler.get_metrics("test_mod")
    assert metrics.module_id == "test_mod"
    assert metrics.status == ModuleStatus.IDLE


def test_fabric_scheduler_pause_resume_restart():
    f = CognitiveExecutionFabric()
    f.scheduler.register_module("mod", lambda x: {"confidence": 0.5})
    assert f.scheduler.pause_module("mod")
    assert f.scheduler.get_metrics("mod").status == ModuleStatus.PAUSED
    assert f.scheduler.resume_module("mod")
    assert f.scheduler.get_metrics("mod").status == ModuleStatus.IDLE
    assert f.scheduler.restart_module("mod")
    assert f.scheduler.get_metrics("mod").error_count == 0
    assert not f.scheduler.pause_module("nonexistent")


def test_fabric_get_modules_status():
    f = CognitiveExecutionFabric()
    f.scheduler.register_module("m1", lambda x: {"confidence": 0.5})
    status = f.get_modules_status()
    assert len(status) == 1
    assert status[0]["module_id"] == "m1"


def test_high_priority_event_ordering():
    bus = FabricEventBus()
    for p, n in [(EventPriority.LOW, "low"), (EventPriority.CRITICAL, "critical")]:
        e = CognitiveFabricEvent(
            event_id=n, timestamp=time.time(),
            source_module="test", target_module=None,
            event_type="t", priority=p,
            correlation_id=None, before_state={}, proposed_state={},
            confidence=1.0,
        )
        bus.publish(e)
    results = bus.query(min_priority=EventPriority.HIGH)
    assert all(e.priority.value >= EventPriority.HIGH.value for e in results)
