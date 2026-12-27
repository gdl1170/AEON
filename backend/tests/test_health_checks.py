"""Health-check component tests: each component reports healthy/degraded/failed
and /health stays API-compatible with the pre-existing top-level fields.
"""
import os
import time

from core.health import (
    DEGRADED,
    FAILED,
    HEALTHY,
    VALID_STATUSES,
    cognitive_runtime_status,
    collect,
    crypto_signing_status,
    knowledge_graph_status,
    perception_status,
    persistence_status,
)


class FakeRuntime:
    def __init__(self, running, alive=True, phase="COLD", cycle_count=3):
        self._running = running
        self.phase = phase
        self.state = FakeCycleState(alive=alive, cycle_count=cycle_count)


class FakeCycleState:
    def __init__(self, alive=True, cycle_count=3):
        self.alive = alive
        self.cycle_count = cycle_count
        self.uptime_seconds = 12.0
        self.pending_messages = 0


class FakeKG:
    def __init__(self, nodes=0, edges=0, violations=0):
        self.nodes = {f"n{i}": object() for i in range(nodes)}
        self.edges = [object() for _ in range(edges)]
        self._guard_violations = [object() for _ in range(violations)]


class FakePerception:
    def __init__(self, status):
        self._status = status

    def status(self):
        if isinstance(self._status, Exception):
            raise self._status
        return self._status


class FakeState:
    def __init__(self, runtime=None, kg=None, last_save=0.0, dirty=0):
        self.runtime = runtime
        self.knowledge_graph = kg
        self._last_save_time = last_save
        self._dirty = dirty


class TestCognitiveRuntime:
    def test_healthy_when_running_and_alive(self):
        report = cognitive_runtime_status(FakeState(runtime=FakeRuntime(running=True)))
        assert report["status"] == HEALTHY
        assert report["running"] is True
        assert report["cycle_count"] == 3

    def test_degraded_when_running_but_not_alive(self):
        report = cognitive_runtime_status(FakeState(runtime=FakeRuntime(running=True, alive=False)))
        assert report["status"] == DEGRADED

    def test_failed_when_not_running(self):
        report = cognitive_runtime_status(FakeState(runtime=FakeRuntime(running=False)))
        assert report["status"] == FAILED

    def test_failed_when_runtime_missing(self):
        report = cognitive_runtime_status(FakeState(runtime=None))
        assert report["status"] == FAILED

    def test_failed_when_runtime_raises(self):
        class Boom:
            @property
            def _running(self):
                raise RuntimeError("boom")

        report = cognitive_runtime_status(FakeState(runtime=Boom()))
        assert report["status"] == FAILED


class TestKnowledgeGraph:
    def test_healthy_empty_graph(self):
        report = knowledge_graph_status(FakeState(kg=FakeKG()))
        assert report["status"] == HEALTHY
        assert report["nodes"] == 0

    def test_healthy_with_data(self):
        report = knowledge_graph_status(FakeState(kg=FakeKG(nodes=5, edges=3)))
        assert report["status"] == HEALTHY
        assert report["nodes"] == 5
        assert report["edges"] == 3

    def test_degraded_on_guard_violations(self):
        report = knowledge_graph_status(FakeState(kg=FakeKG(nodes=2, violations=1)))
        assert report["status"] == DEGRADED
        assert report["guard_violations"] == 1

    def test_failed_when_missing(self):
        report = knowledge_graph_status(FakeState(kg=None))
        assert report["status"] == FAILED


class TestCryptoSigning:
    def test_returns_valid_status(self):
        report = crypto_signing_status()
        assert report["status"] in VALID_STATUSES
        assert "pynacl_available" in report
        assert "sign_roundtrip" in report


class TestPerception:
    def test_healthy_when_idle_by_design(self):
        report = perception_status(FakePerception({"running": False, "autostart": False, "schedule_active": False}))
        assert report["status"] == HEALTHY
        assert report["running"] is False

    def test_healthy_when_running(self):
        report = perception_status(FakePerception({"running": True, "autostart": True, "total_scans": 5}))
        assert report["status"] == HEALTHY
        assert report["total_scans"] == 5

    def test_degraded_when_autostart_but_not_running(self):
        report = perception_status(FakePerception({"running": False, "autostart": True}))
        assert report["status"] == DEGRADED

    def test_failed_when_status_raises(self):
        report = perception_status(FakePerception(RuntimeError("broken")))
        assert report["status"] == FAILED

    def test_degraded_when_manager_missing(self):
        report = perception_status(None)
        assert report["status"] == DEGRADED


class TestPersistence:
    def test_healthy_when_file_fresh(self, tmp_path, monkeypatch):
        state_file = tmp_path / "state.json"
        state_file.write_text('{"x": 1}')
        monkeypatch.setattr("core.persistence.SAVE_PATH", str(state_file))
        report = persistence_status(FakeState(last_save=time.time(), dirty=0))
        assert report["status"] == HEALTHY
        assert report["exists"] is True
        assert report["size_bytes"] > 0

    def test_healthy_when_recent_in_memory_save(self, tmp_path, monkeypatch):
        state_file = tmp_path / "state.json"
        state_file.write_text('{"x": 1}')
        os.utime(state_file, (time.time() - 500, time.time() - 500))
        monkeypatch.setattr("core.persistence.SAVE_PATH", str(state_file))
        report = persistence_status(FakeState(last_save=time.time(), dirty=0))
        assert report["status"] == HEALTHY

    def test_degraded_when_file_missing(self, tmp_path, monkeypatch):
        monkeypatch.setattr("core.persistence.SAVE_PATH", str(tmp_path / "nope.json"))
        report = persistence_status(FakeState())
        assert report["status"] == DEGRADED
        assert report["exists"] is False

    def test_failed_when_file_empty(self, tmp_path, monkeypatch):
        state_file = tmp_path / "state.json"
        state_file.write_text("")
        monkeypatch.setattr("core.persistence.SAVE_PATH", str(state_file))
        report = persistence_status(FakeState())
        assert report["status"] == FAILED


class TestCollectAndApi:
    def test_collect_has_all_components(self):
        state = FakeState(runtime=FakeRuntime(running=False), kg=FakeKG())
        components = collect(state, FakePerception({"running": False, "autostart": False}))
        assert set(components) == {
            "cognitive_runtime",
            "knowledge_graph",
            "crypto_signing",
            "perception",
            "persistence",
            "encoder",
        }
        for name, report in components.items():
            assert report["status"] in VALID_STATUSES, name

    def test_health_endpoint_compatible_and_additive(self):
        from fastapi.testclient import TestClient

        from main import app

        client = TestClient(app)
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "alive"
        assert data["system"] == "AEON"
        assert "crypto" in data
        assert "perception" in data
        components = data["components"]
        assert set(components) == {
            "cognitive_runtime",
            "knowledge_graph",
            "crypto_signing",
            "perception",
            "persistence",
            "encoder",
        }
        for name, report in components.items():
            assert report["status"] in VALID_STATUSES, name
