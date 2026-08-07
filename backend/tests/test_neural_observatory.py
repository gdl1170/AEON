"""Neural Observatory (Fase 1: event monitoring infrastructure).

Verifies the observability layer added on top of the existing EventBus
without touching the cognitive engine:

  1. NeuralActivityEvent serialization (fields, to_dict, from_dict).
  2. NeuralObservatoryService collects EventBus events via the additive
     bridge (no engine mutation).
  3. Circular buffer is bounded and keeps the newest activity.
  4. Statistics aggregate per module / region / event type, plus running
     totals for intensity, duration, confidence, reads, writes, depth.
  5. Subscribers (SSE fan-out) are notified synchronously per record.
  6. API endpoints (GET /observatory/{activity,stats,modules,stream})
     are registered and read-only.
"""
import json
import time

import pytest

from core.event_bus import EventBus
from core.neural_observatory import (
    COGNITIVE_REGIONS,
    NeuralActivityEvent,
    NeuralObservatoryService,
    infer_region,
)


class TestNeuralActivityEvent:
    def test_fields_present(self):
        ev = NeuralActivityEvent(
            timestamp=1.5,
            module_name="reasoning_engine",
            cognitive_region="reasoning",
            event_type="reasoning.completed",
            intensity=0.8,
            duration_ms=12.0,
            confidence=0.9,
            memory_reads=4,
            memory_writes=1,
            reasoning_depth=3,
        )
        assert ev.timestamp == 1.5
        assert ev.module_name == "reasoning_engine"
        assert ev.cognitive_region == "reasoning"
        assert ev.event_type == "reasoning.completed"
        assert ev.intensity == 0.8
        assert ev.duration_ms == 12.0
        assert ev.confidence == 0.9
        assert ev.memory_reads == 4
        assert ev.memory_writes == 1
        assert ev.reasoning_depth == 3

    def test_to_dict_contains_all_fields(self):
        ev = NeuralActivityEvent(
            timestamp=2.0, module_name="m", cognitive_region="r",
            event_type="custom",
        )
        d = ev.to_dict()
        assert set(d) == {
            "id", "timestamp", "module_name", "cognitive_region", "event_type",
            "intensity", "duration_ms", "confidence", "memory_reads",
            "memory_writes", "reasoning_depth",
        }

    def test_from_dict_roundtrip(self):
        ev = NeuralActivityEvent(
            timestamp=3.0, module_name="m", cognitive_region="r",
            event_type="custom", intensity=0.7, duration_ms=5.0,
            confidence=0.6, memory_reads=2, memory_writes=3, reasoning_depth=4,
        )
        restored = NeuralActivityEvent.from_dict(ev.to_dict())
        assert restored is not None
        assert restored.to_dict() == ev.to_dict()

    def test_from_dict_none_and_garbage(self):
        assert NeuralActivityEvent.from_dict(None) is None
        assert NeuralActivityEvent.from_dict({"timestamp": "nope"}) is None

    def test_infer_region(self):
        assert infer_region("reasoning_engine", "x") == "reasoning"
        assert infer_region("unknown", "memory.retrieved") == "memory_consolidation"
        assert infer_region("unknown", "totally_unknown") == "system"
        assert infer_region("unknown", "custom", {"cognitive_region": "decision"}) == "decision"


class TestNeuralObservatoryService:
    def test_bridge_records_bus_events(self):
        bus = EventBus()
        svc = NeuralObservatoryService(event_bus=bus).start()
        bus.publish(
            "memory.stored",
            {"confidence": 0.9, "memory_writes": 2},
            source="knowledge_acquisition_engine",
        )
        bus.publish(
            "reasoning.completed",
            {"reasoning_depth": 5},
            source="reasoning_engine",
            priority="high",
        )
        assert svc.stats()["total"] == 2
        events = svc.recent(10)
        assert events[0].module_name == "knowledge_acquisition_engine"
        assert events[0].cognitive_region == "knowledge_acquisition"
        assert events[0].memory_writes == 2
        assert events[1].cognitive_region == "reasoning"
        assert events[1].reasoning_depth == 5

    def test_bridge_records_system_tick_heartbeat(self):
        bus = EventBus()
        svc = NeuralObservatoryService(event_bus=bus).start()
        bus.publish("system.tick", {"ts": time.time()}, source="cognitive_runtime")
        assert svc.stats()["total"] == 1
        ev = svc.recent(1)[0]
        assert ev.event_type == "system.tick"
        assert ev.cognitive_region == "system"

    def test_record_direct_api(self):
        svc = NeuralObservatoryService(event_bus=None)
        ev = svc.record(
            "validation", "validated", intensity=0.4, confidence=0.8,
            memory_reads=1, memory_writes=0, reasoning_depth=2,
        )
        assert ev.cognitive_region == "validation"
        assert svc.stats()["total"] == 1
        assert svc.recent(1)[0].to_dict() == ev.to_dict()

    def test_circular_buffer_bounded(self):
        svc = NeuralObservatoryService(event_bus=None, buffer_size=3)
        for i in range(5):
            svc.record(f"mod{i}", "custom")
        recent = svc.recent(10)
        assert len(recent) == 3
        assert [e.module_name for e in recent] == ["mod2", "mod3", "mod4"]

    def test_stats_aggregation(self):
        svc = NeuralObservatoryService(event_bus=None)
        svc.record("reasoning_engine", "reasoning.completed", intensity=0.8,
                   duration_ms=10.0, confidence=0.9, memory_reads=4,
                   memory_writes=1, reasoning_depth=3)
        svc.record("reasoning_engine", "reasoning.completed", intensity=0.4,
                   duration_ms=2.0, confidence=0.5, memory_reads=1,
                   memory_writes=0, reasoning_depth=1)
        svc.record("perception", "perception.scanned", intensity=0.6,
                   duration_ms=5.0, confidence=0.7)
        stats = svc.stats(window=100)
        assert stats["total"] == 3
        assert stats["by_module"]["reasoning_engine"] == 2
        assert stats["by_region"]["reasoning"] == 2
        assert stats["by_event_type"]["reasoning.completed"] == 2
        assert stats["totals"]["memory_reads"] == 5
        assert stats["totals"]["memory_writes"] == 1
        assert stats["totals"]["reasoning_depth"] == 4
        assert stats["averages"]["intensity"] == round((0.8 + 0.4 + 0.6) / 3, 3)
        assert stats["regions_window"]["reasoning"]["count"] == 2

    def test_modules_list(self):
        svc = NeuralObservatoryService(event_bus=None)
        svc.record("reasoning_engine", "custom")
        svc.record("perception", "custom")
        svc.record("perception", "custom")
        modules = svc.modules()
        assert [m["module"] for m in modules] == ["perception", "reasoning_engine"]
        assert modules[0]["region"] in COGNITIVE_REGIONS

    def test_subscribers_notified(self):
        svc = NeuralObservatoryService(event_bus=None)
        seen = []

        def handler(event):
            seen.append(event.to_dict())

        svc.subscribe(handler)
        svc.record("reasoning_engine", "reasoning.completed")
        assert len(seen) == 1
        svc.unsubscribe(handler)
        svc.record("perception", "perception.scanned")
        assert len(seen) == 1

    def test_activity_filters(self):
        svc = NeuralObservatoryService(event_bus=None)
        svc.record("reasoning_engine", "reasoning.completed")
        svc.record("perception", "perception.scanned")
        assert len(svc.activity(module_name="reasoning_engine")) == 1
        assert len(svc.activity(cognitive_region="perception")) == 1
        assert len(svc.activity(event_type="reasoning.completed")) == 1
        assert len(svc.activity(event_type="missing")) == 0

    def test_persistence_roundtrip(self):
        svc = NeuralObservatoryService(event_bus=None)
        svc.record("reasoning_engine", "reasoning.completed")
        data = svc.to_dict()
        svc2 = NeuralObservatoryService(event_bus=None)
        svc2.from_dict(data)
        assert svc2.stats()["total"] == 1
        assert svc2.recent(1)[0].to_dict() == svc.recent(1)[0].to_dict()


class TestAPI:
    def test_endpoints_read_only(self):
        from fastapi.testclient import TestClient

        from main import app

        client = TestClient(app)
        activity = client.get("/api/v1/observatory/activity?limit=10")
        assert activity.status_code == 200
        assert activity.json()["service"] == "neural_observatory"
        assert "events" in activity.json() and "total" in activity.json()

        stats = client.get("/api/v1/observatory/stats")
        assert stats.status_code == 200
        assert "stats" in stats.json()
        assert "by_region" in stats.json()["stats"]

        modules = client.get("/api/v1/observatory/modules")
        assert modules.status_code == 200
        assert "modules" in modules.json() and "regions" in modules.json()

    @pytest.mark.asyncio
    async def test_stream_generator_emits_connected_frame(self):
        from api.routes.observatory_neural import _stream_events

        gen = _stream_events("client-x")
        try:
            frame = await anext(gen)
            assert frame.startswith("data: ")
            payload = json.loads(frame[len("data: "):])
            assert payload["type"] == "connected"
            assert payload["client_id"] == "client-x"
        finally:
            await gen.aclose()


class TestMetricsAPI:
    def test_metrics_endpoints(self):
        from fastapi.testclient import TestClient

        from main import app

        client = TestClient(app)
        client.post("/api/v1/stream/inject")
        summary = client.get("/api/v1/observatory/metrics/summary")
        assert summary.status_code == 200
        assert set(summary.json()["metrics"]) == {
            "activation", "memory", "reasoning", "lifetime", "timestamp",
        }

        activation = client.get("/api/v1/observatory/metrics/activation")
        assert activation.status_code == 200
        assert "activation" in activation.json()

        memory = client.get("/api/v1/observatory/metrics/memory")
        assert memory.status_code == 200
        assert set(memory.json()["memory"]["stores"]) == {
            "working_memory", "episodic_memory", "semantic_memory",
            "reasoning_memory", "candidate_knowledge",
        }

        reasoning = client.get("/api/v1/observatory/metrics/reasoning")
        assert reasoning.status_code == 200
        assert "reasoning" in reasoning.json()

    @pytest.mark.asyncio
    async def test_metrics_stream_initial_frame_has_data(self):
        from api.routes.observatory_neural import _stream_metrics

        gen = _stream_metrics("client-y")
        try:
            frame = await anext(gen)
            assert frame.startswith("data: ")
            payload = json.loads(frame[len("data: "):])
            assert payload["type"] == "metrics"
            assert "data" in payload
            assert set(payload["data"]) == {
                "activation", "memory", "reasoning", "lifetime", "timestamp",
            }
        finally:
            await gen.aclose()

    def test_metrics_stream_fanout_uses_data_envelope(self):
        import asyncio

        from api.routes.observatory_neural import _metrics_queues, _trigger_metrics_stream

        queue: asyncio.Queue = asyncio.Queue(maxsize=4)
        _metrics_queues["test-fanout"] = queue
        try:
            _trigger_metrics_stream(object())
            assert not queue.empty()
            payload = json.loads(queue.get_nowait())
            assert payload["type"] == "metrics"
            assert "data" in payload
            assert set(payload["data"]) == {
                "activation", "memory", "reasoning", "lifetime", "timestamp",
            }
        finally:
            _metrics_queues.pop("test-fanout", None)
