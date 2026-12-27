"""B2: a runtime says whether what it learns survives, and stays coherent if not."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from core import launch_policy, state_artifacts
from core.launch_policy import durability_report

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.dirname(BACKEND)

SCRIPT = r"""
import json, os, sys
sys.path[:0] = [os.environ["PROBE_REPO"], os.environ["PROBE_BACKEND"]]
os.chdir(os.environ["PROBE_BACKEND"])
from core import persistence, persistence_safety
persistence.SAVE_PATH = persistence_safety.SAVE_PATH = os.environ["PROBE_STATE"]
import main
from fastapi.testclient import TestClient
from core import state_manager
out = {}
with TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 1),
                raise_server_exceptions=False) as c:
    kg = state_manager.get_state().knowledge_graph
    has = lambda: any("zentoria" in str(n.label).lower() for n in kg.nodes.values())
    out["before"] = has()
    if os.environ.get("PROBE_LEARN"):
        reg = c.post("/api/v1/source-continuum/register", json={"origin": "probe.txt", "source_type": "file",
            "units": ["Zentoria è un linguaggio di programmazione.", "Zentoria supporta la programmazione funzionale."]}).json()
        proc = c.post("/api/v1/source-continuum/sources/%s/process" % reg["source_id"], json={"max_units": 2, "reason": "probe"}).json()
        out["durable"] = proc["durable"]
        out["policy"] = proc["persistence_policy"]
        out["learned"] = has()
    out["health_durable"] = c.get("/health").json()["durable"]
    if os.environ.get("PROBE_LEARN") and proc["durable"]:
        import time
        from core.persistence import mark_dirty
        mark_dirty("*")
        gs = state_manager.get_state()
        gs.persist(force=True)
        state_manager._save_done.wait(30)
print("RESULT" + json.dumps(out))
"""


def _run(tmp_path, policy, learn):
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    env = {**os.environ, "AEON_DATA_DIR": str(data), "USERS_FILE": str(data / "users.json"),
           "AEON_PERSISTENCE_POLICY": policy, "AEON_ALLOW_DEV_BYPASS": "1",
           "AEON_JWT_SECRET": "probe" + "x" * 40, "PROBE_STATE": str(tmp_path / "state.json"),
           "PROBE_REPO": REPO, "PROBE_BACKEND": BACKEND}
    env.pop("AEON_MAINTENANCE_MODE", None)
    env.pop("MAINTENANCE_MODE", None)
    if learn:
        env["PROBE_LEARN"] = "1"
    proc = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True,
                          env=env, timeout=150, cwd=BACKEND)
    line = [l for l in proc.stdout.splitlines() if l.startswith("RESULT")]
    assert line, proc.stderr[-1500:]
    return json.loads(line[0][6:]), sorted(os.listdir(data))


def test_read_only_declares_loss_and_writes_no_evolutionary_sidecar(tmp_path):
    first, files = _run(tmp_path, "read_only", True)
    assert first["durable"] is False and first["learned"] is True
    assert first["policy"] == "read_only" and first["health_durable"] is False
    assert not [f for f in files if f.endswith(".json") and f != "users.json"], files
    second, _ = _run(tmp_path, "read_only", False)
    assert second["before"] is False


def test_authorised_declares_durable_and_the_node_survives(tmp_path):
    first, files = _run(tmp_path, "authorised", True)
    assert first["durable"] is True and first["learned"] is True
    assert first["health_durable"] is True
    second, _ = _run(tmp_path, "authorised", False)
    assert second["before"] is True


@pytest.mark.parametrize("policy,durable", [("read_only", False), ("authorised", True), ("typo", False)])
def test_durability_report_follows_the_policy(policy, durable):
    report = durability_report({launch_policy.POLICY_ENV: policy})
    assert report["durable"] is durable


def test_gate_refuses_sidecars_but_not_security_stores_when_read_only(monkeypatch):
    monkeypatch.setattr(state_artifacts, "is_canonical_writer", lambda: False)
    from core.state_artifacts import SIDECAR_REGISTRY, SidecarClass
    sidecar = next(s for s in SIDECAR_REGISTRY.values()
                   if s.cls is SidecarClass.GOVERNED_SIDECAR)
    security = next(s for s in SIDECAR_REGISTRY.values()
                    if s.cls is SidecarClass.SECURITY_STORE)
    allowed, reason, _ = state_artifacts.authorize(sidecar, sidecar.writers[0], force=False, mode="m")
    assert (allowed, reason) == (False, "launch_read_only")
    allowed, reason, _ = state_artifacts.authorize(sidecar, sidecar.writers[0], force=True, mode="m")
    assert allowed is False
    allowed, reason, _ = state_artifacts.authorize(security, security.writers[0], force=False, mode="m")
    assert allowed is True, reason


def test_read_only_refusal_warns_once(monkeypatch, caplog):
    import logging
    monkeypatch.setattr(state_artifacts, "_READ_ONLY_WARNED", set())
    with caplog.at_level(logging.WARNING, logger=state_artifacts.log.name):
        for _ in range(3):
            state_artifacts._refuse("launch_read_only", "/x/a.json")
    assert len([r for r in caplog.records if "/x/a.json" in r.getMessage()]) == 1
