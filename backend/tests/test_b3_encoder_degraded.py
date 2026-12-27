"""B3: a missing encoder degrades /ask explicitly instead of a 500 on every question."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys

import numpy as np

from core.cognitive_engine import CognitiveEngine

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.dirname(BACKEND)

SCRIPT = r"""
import json, os, sys
sys.path[:0] = [os.environ["PROBE_REPO"], os.environ["PROBE_BACKEND"]]
os.chdir(os.environ["PROBE_BACKEND"])
import core.cognitive_engine as ce
ce._USE_SENTENCE_TRANSFORMERS = False
ce._SENTENCE_MODEL = None
from core import persistence, persistence_safety
persistence.SAVE_PATH = persistence_safety.SAVE_PATH = os.environ["PROBE_STATE"]
import main
from fastapi.testclient import TestClient
with TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 1),
                raise_server_exceptions=False) as c:
    r = c.post("/api/v1/ask", json={"question": "cos'è il python?"})
    h = c.get("/health").json()
    t = c.get("/api/v1/network/trace", params={"q": "python"})
    print("RESULT" + json.dumps({"status": r.status_code, "ask": r.json(), "encoder": h["components"]["encoder"],
                                 "trace": t.status_code, "activated": t.json().get("activated_neurons")}))
"""


def test_blob_with_other_dimension_degrades_ask_health_and_trace(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    state = tmp_path / "state.json"
    shutil.copyfile(os.path.join(BACKEND, "state.json"), state)
    env = {**os.environ, "AEON_DATA_DIR": str(data), "USERS_FILE": str(data / "users.json"),
           "AEON_PERSISTENCE_POLICY": "read_only", "AEON_ALLOW_DEV_BYPASS": "1",
           "AEON_JWT_SECRET": secrets.token_hex(24), "PROBE_STATE": str(state),
           "PROBE_REPO": REPO, "PROBE_BACKEND": BACKEND}
    proc = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True,
                          env=env, timeout=150, cwd=BACKEND)
    line = [l for l in proc.stdout.splitlines() if l.startswith("RESULT")]
    assert line, proc.stderr[-1500:]
    out = json.loads(line[0][6:])
    assert out["status"] == 200
    assert out["ask"]["response_mode"] == "degraded"
    assert out["ask"]["confidence"] == 0.0
    assert "modello" in out["ask"]["answer"]
    assert out["encoder"]["status"] == "degraded"
    assert out["encoder"]["encoder_available"] is False
    assert out["encoder"]["embedding_dim"] == 64
    assert out["encoder"]["neuron_dims"] == [384]
    assert out["trace"] == 200
    assert out["activated"] == []


def test_dimension_status_is_coherent_on_a_matching_engine():
    engine = CognitiveEngine(n_neurons=3, n_dims=32, embedding_mode="legacy")
    status = engine.dimension_status()
    assert status["coherent"] is True
    assert status["neuron_dims"] == [engine.n_dims]


def test_dimension_status_detects_a_mismatch_without_rescaling():
    engine = CognitiveEngine(n_neurons=2, n_dims=32, embedding_mode="legacy")
    neuron = next(iter(engine.neurons.values()))
    neuron.internal_state = np.zeros(384)
    status = engine.dimension_status()
    assert status["coherent"] is False
    assert sorted(status["neuron_dims"]) == [32, 384]
    assert neuron.internal_state.shape == (384,)


def test_ask_answer_never_invents_on_degradation():
    import main
    assert "non posso rispondere" in main.EMBEDDING_DEGRADED_ANSWER.lower()
    json.dumps(main.EMBEDDING_DEGRADED_ANSWER)
