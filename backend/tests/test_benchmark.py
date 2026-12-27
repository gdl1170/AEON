import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def isolated_save_path(tmp_path, monkeypatch):
    """TD-001 isolation: never write the certified baseline.

    test_persistence_roundtrip calls save_state()/load_state() on the real
    get_state(); redirecting SAVE_PATH to a temp file keeps the certified
    baseline (28a4dc2eadffd6f0) byte-exact across the whole suite."""
    import core.persistence as persistence

    monkeypatch.setattr(persistence, "SAVE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(persistence, "_ASSET_DIR", str(tmp_path / "state_assets"))
    yield


def test_api_response_time():
    from main import app
    client = TestClient(app)
    t0 = time.perf_counter()
    resp = client.get("/health")
    dt = time.perf_counter() - t0
    assert resp.status_code == 200
    assert dt < 1.0, f"Health endpoint too slow: {dt:.3f}s"


def test_cognitive_cycle_time():
    from main import app
    client = TestClient(app)
    t0 = time.perf_counter()
    resp = client.post("/api/v1/ask", json={"question": "What is AI?"})
    dt = time.perf_counter() - t0
    assert resp.status_code == 200
    assert dt < 5.0, f"Cognitive cycle too slow: {dt:.3f}s"


def test_memory_retrieval_speed():
    from core.cognitive_engine import CognitiveEngine
    from core.evolutionary_memory import EvolutionaryMemory
    memory = EvolutionaryMemory()
    engine = CognitiveEngine()
    embedding = engine.embed_text("test query")
    t0 = time.perf_counter()
    _ = memory.retrieve(embedding, top_k=5)
    dt = time.perf_counter() - t0
    assert dt < 0.5, f"Memory retrieval too slow: {dt:.3f}s"


def test_persistence_roundtrip():
    from core.persistence import load_state, save_state
    from core.state_manager import get_state
    s = get_state()
    t0 = time.perf_counter()
    save_state(
        s.engine, s.memory, s.learning,
        s.meta, s.evaluator, s.budget,
        s.identity, s.state, s.scanner, s.file_parser,
        s.reasoning, s.simulation, s.autonomy,
        s.exploration, s.progression, s.communication,
        s.plugins,
    )
    save_time = time.perf_counter() - t0
    assert save_time < 2.0, f"Save too slow: {save_time:.3f}s"

    t0 = time.perf_counter()
    load_state(
        s.engine, s.memory, s.learning,
        s.meta, s.evaluator, s.budget,
        s.identity, s.state, s.scanner, s.file_parser,
        s.reasoning, s.simulation, s.autonomy,
        s.exploration, s.progression, s.communication,
        s.plugins,
    )
    load_time = time.perf_counter() - t0
    assert load_time < 2.0, f"Load too slow: {load_time:.3f}s"
