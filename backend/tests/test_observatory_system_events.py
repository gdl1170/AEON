"""System lifecycle events for AEONObservatory.

Invariants verified here:
  1. The six system event types exist on EventType (uppercase, as emitted).
  2. Every event carries timestamp, component, status and metadata.
  3. AEONObservatory convenience record_* methods publish the six events.
  4. Replay (build_replay) and snapshot (record_snapshot/compare_snapshots)
     keep working with the new events (additive, compatible).
  5. Wiring: perception scan failures publish SOURCE_ADAPTER_ERROR,
     ordered_shutdown publishes SHUTDOWN_COMPLETE, /health publishes
     CRYPTO_HEALTH_CHECK.
"""
import pytest

from core.evolution_event_collector import EventType, EvolutionEventCollector
from core.observatory import AEONObservatory


class TestEventTypes:
    def test_system_event_types_exist(self):
        for member in (
            EventType.SYSTEM_SECURITY_CHECK,
            EventType.CRYPTO_HEALTH_CHECK,
            EventType.PERCEPTION_STARTED,
            EventType.PERCEPTION_STOPPED,
            EventType.SOURCE_ADAPTER_ERROR,
            EventType.SHUTDOWN_COMPLETE,
        ):
            assert member.name == member.value
            assert member.value in {
                "SYSTEM_SECURITY_CHECK", "CRYPTO_HEALTH_CHECK",
                "PERCEPTION_STARTED", "PERCEPTION_STOPPED",
                "SOURCE_ADAPTER_ERROR", "SHUTDOWN_COMPLETE",
            }


class TestStatusField:
    def test_event_carries_default_status(self):
        collector = EvolutionEventCollector()
        collector.publish(component="perception", event_type="PERCEPTION_STARTED")
        event = collector.events[-1]
        assert event.status == "ok"
        assert event.timestamp > 0
        assert event.component == "perception"
        assert event.metadata == {}

    def test_publish_accepts_status(self):
        collector = EvolutionEventCollector()
        collector.publish(
            component="crypto", event_type="CRYPTO_HEALTH_CHECK",
            status="failed", metadata={"algorithm": "Ed25519"},
        )
        event = collector.events[-1]
        assert event.status == "failed"
        assert event.metadata == {"algorithm": "Ed25519"}

    def test_to_dict_includes_status(self):
        collector = EvolutionEventCollector()
        collector.publish(component="system", event_type="SHUTDOWN_COMPLETE", status="degraded")
        d = collector.events[-1].to_dict()
        assert d["status"] == "degraded"
        assert d["timestamp"] > 0
        assert d["component"] == "system"

    def test_record_event_status_passthrough(self):
        obs = AEONObservatory()
        obs.record_event(component="system", event_type="SHUTDOWN_COMPLETE", status="degraded")
        assert obs.events.events[-1].status == "degraded"


class TestObservatoryMethods:
    def test_system_security_check(self):
        obs = AEONObservatory()
        obs.record_system_security_check(
            status="ok", environment="development", auth_required=True,
        )
        event = obs.events.events[-1]
        assert event.component == "system"
        assert event.event_type == "SYSTEM_SECURITY_CHECK"
        assert event.status == "ok"
        assert event.after_state["auth_required"] is True

    def test_crypto_health_check(self):
        obs = AEONObservatory()
        obs.record_crypto_health_check(
            status="failed", algorithm="unknown", error="no pynacl",
            metadata={"probe": "/health"},
        )
        event = obs.events.events[-1]
        assert event.component == "crypto"
        assert event.event_type == "CRYPTO_HEALTH_CHECK"
        assert event.status == "failed"
        assert event.after_state["algorithm"] == "unknown"
        assert event.metadata == {"probe": "/health"}

    def test_perception_started_and_stopped(self):
        obs = AEONObservatory()
        obs.record_perception_started()
        obs.record_perception_stopped(status="ok", total_scans=3)
        events = obs.events.events[-2:]
        assert [e.event_type for e in events] == ["PERCEPTION_STARTED", "PERCEPTION_STOPPED"]
        assert all(e.component == "perception" for e in events)
        assert all(e.status == "ok" for e in events)
        assert events[1].after_state["total_scans"] == 3

    def test_source_adapter_error(self):
        obs = AEONObservatory()
        obs.record_source_adapter_error(
            adapter="web_scanner", error="timeout", metadata={"running": True},
        )
        event = obs.events.events[-1]
        assert event.component == "source_adapters"
        assert event.event_type == "SOURCE_ADAPTER_ERROR"
        assert event.status == "failed"
        assert event.after_state["adapter"] == "web_scanner"
        assert event.after_state["error"] == "timeout"

    def test_shutdown_complete(self):
        obs = AEONObservatory()
        obs.record_shutdown_complete(status="ok", perception="stopped", residuals={})
        event = obs.events.events[-1]
        assert event.component == "system"
        assert event.event_type == "SHUTDOWN_COMPLETE"
        assert event.status == "ok"
        assert event.after_state["perception"] == "stopped"

    def test_get_system_events_filters(self):
        obs = AEONObservatory()
        obs.record_system_security_check()
        obs.record_crypto_health_check()
        obs.record_perception_started()
        obs.record_perception_stopped()
        obs.record_source_adapter_error(adapter="web_scanner", error="boom")
        obs.record_shutdown_complete()
        obs.record_event(component="knowledge", event_type="knowledge_added")
        events = obs.get_system_events()
        assert len(events) == 6
        assert {e["event_type"] for e in events} == {
            "SYSTEM_SECURITY_CHECK", "CRYPTO_HEALTH_CHECK",
            "PERCEPTION_STARTED", "PERCEPTION_STOPPED",
            "SOURCE_ADAPTER_ERROR", "SHUTDOWN_COMPLETE",
        }
        assert all("status" in e and "timestamp" in e and "component" in e for e in events)

    def test_get_state_additive_system_events_key(self):
        obs = AEONObservatory()
        obs.record_shutdown_complete()
        state = obs.get_state()
        assert state["system_events"] == 1
        assert "events" in state and "snapshots" in state


class TestReplayAndSnapshotCompat:
    def test_replay_finds_system_event_with_response_id(self):
        obs = AEONObservatory()
        obs.record_crypto_health_check(
            status="ok", metadata={"response_id": "resp-abc-123"},
        )
        replay = obs.build_replay("resp-abc-123")
        assert replay["replay_available"] is True
        assert len(replay["events"]) == 1
        assert replay["events"][0]["event_type"] == "CRYPTO_HEALTH_CHECK"
        assert replay["events"][0]["status"] == "ok"

    def test_snapshots_unchanged_with_system_events_present(self):
        obs = AEONObservatory()
        obs.record_perception_started()
        obs.record_shutdown_complete()
        a = obs.record_snapshot("before", {"knowledge_graph": {"total_nodes": 1}})
        b = obs.record_snapshot("after", {"knowledge_graph": {"total_nodes": 5}})
        compare = obs.compare_snapshots(a, b)
        assert compare["valid"] is True
        assert compare["component_diffs"][0]["changes"][0]["before"] == 1
        assert compare["component_diffs"][0]["changes"][0]["after"] == 5

    def test_export_json_contains_events_with_status(self):
        import json

        obs = AEONObservatory()
        obs.record_perception_started()
        payload = json.loads(obs.export_json(export_type="events"))
        assert payload["events"]
        assert all("status" in e for e in payload["events"])

    def test_export_csv_contains_system_events(self):
        obs = AEONObservatory()
        obs.record_shutdown_complete()
        csv_text = obs.export_csv(export_type="events")
        assert "SHUTDOWN_COMPLETE" in csv_text


class TestWiring:
    @pytest.mark.asyncio
    async def test_perception_source_error_published(self):
        from core.perception import PerceptionManager

        class FakeObservatory:
            def __init__(self):
                self.events = []

            def record_source_adapter_error(self, adapter, error, metadata=None, **kw):
                self.events.append({"adapter": adapter, "error": error, "metadata": metadata})

        observatory = FakeObservatory()
        manager = PerceptionManager(
            scanner_provider=lambda: None,
            observatory=observatory,
            autostart=False, loop_interval=0.5,
        )
        manager._record_source_error("web_scanner", "connection refused")
        assert observatory.events[-1]["adapter"] == "web_scanner"
        assert observatory.events[-1]["error"] == "connection refused"

    @pytest.mark.asyncio
    async def test_ordered_shutdown_publishes_shutdown_complete(self, monkeypatch):
        import core.shutdown as shutdown

        class FakePerception:
            async def stop(self):
                pass

        class FakeObservatory:
            def __init__(self):
                self.events = []

            def record_shutdown_complete(self, status="ok", **details):
                self.events.append({"status": status, **details})

        observatory = FakeObservatory()

        class FakeState:
            observatory = None

        FakeState.observatory = observatory

        monkeypatch.setattr(shutdown, "_EXECUTOR_MODULES", [])
        await shutdown.ordered_shutdown(state=FakeState(), perception=FakePerception())

        assert observatory.events[-1]["status"] == "ok"
        for key in ("perception", "accf", "executors", "cancelled_tasks", "residuals"):
            assert key in observatory.events[-1]

    @pytest.mark.asyncio
    async def test_ordered_shutdown_degrades_on_errors(self, monkeypatch):
        import core.shutdown as shutdown

        class FakePerception:
            async def stop(self):
                raise RuntimeError("boom")

        class FakeObservatory:
            def __init__(self):
                self.events = []

            def record_shutdown_complete(self, status="ok", **details):
                self.events.append({"status": status})

        class FakeState:
            observatory = FakeObservatory()

        monkeypatch.setattr(shutdown, "_EXECUTOR_MODULES", [])
        await shutdown.ordered_shutdown(state=FakeState(), perception=FakePerception())
        assert FakeState.observatory.events[-1]["status"] == "degraded"

    def test_health_endpoint_publishes_crypto_event(self):
        from fastapi.testclient import TestClient

        from main import app, gs

        obs = gs.observatory
        before = len(obs.get_system_events(limit=100000))
        client = TestClient(app)
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "alive"
        events = obs.get_system_events(limit=100000)
        crypto_events = [e for e in events if e["event_type"] == "CRYPTO_HEALTH_CHECK"]
        assert len(crypto_events) > before or crypto_events
        assert crypto_events[0]["status"] in ("ok", "failed")
        assert crypto_events[0]["component"] == "crypto"
