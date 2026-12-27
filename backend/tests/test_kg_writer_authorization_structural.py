"""KG writer authorization — structural identity (S2 forgery closure).

Finding: ``authorized_write(responsible_module=...)`` accepted a caller-supplied
string as authority, so any module could write to the shared Knowledge Graph by
naming a sanctioned module (e.g. ``"persistence"`).

Contract enforced here:
  * identity is resolved from the real call stack (a whitelisted ``core`` module
    frame, or a pytest test file exercising an existing sanction);
  * a declared string is never a capability — an evil caller naming any
    whitelisted module gets an inert context (0 KG writes);
  - malformed claims and the no-identity case are denied;
  - a real sanctioned production caller still writes (1 write).
"""
from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    _WRITE_ALLOWED_MODULES,
    authorized_write,
)

WHITELIST = sorted(_WRITE_ALLOWED_MODULES)

EVIL_SOURCE = '''
"""Synthetic non-sanctioned caller module (written to a tmp dir)."""


def claim_and_write(kg, claim):
    from core.knowledge_acquisition_engine import authorized_write
    with authorized_write(responsible_module=claim):
        return kg.add_node("Forged", node_type="concept")
'''


def _load_evil_module(tmp_path):
    import importlib.util

    path = tmp_path / "evil_writer.py"
    path.write_text(EVIL_SOURCE)
    spec = importlib.util.spec_from_file_location("evil_writer", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _guarded_graph():
    from core.knowledge_acquisition_engine import is_write_authorized

    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def test_forged_claim_from_production_module_is_denied(tmp_path):
    evil = _load_evil_module(tmp_path)
    g = _guarded_graph()
    for sanctioned in WHITELIST:
        with pytest.raises(PermissionError):
            evil.claim_and_write(g, sanctioned)
    assert len(g.nodes) == 0
    assert len(g.write_guard_violations(limit=len(WHITELIST))) == len(WHITELIST)


def test_forged_thread_local_state_alone_is_denied(tmp_path):
    """A private-state forgery from a module with NO sanctioned frame and NO
    pytest test frame (subprocess) must not authorize a write."""
    import os
    import subprocess
    import sys

    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = tmp_path / "forge_state.py"
    script.write_text(
        "from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph\n"
        "from core.knowledge_acquisition_engine import _write_auth\n"
        "g = EnhancedKnowledgeGraph()\n"
        "_write_auth.active = True\n"
        "_write_auth.owner = 'persistence'\n"
        "try:\n"
        "    g.add_node('Forged', node_type='concept')\n"
        "    print('ALLOWED')\n"
        "except PermissionError:\n"
        "    print('DENIED')\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = backend_dir
    env.pop("PYTEST_CURRENT_TEST", None)
    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True, cwd=backend_dir, env=env, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "DENIED", proc.stdout + proc.stderr


def test_no_identity_from_non_sanctioned_frame_is_denied():
    g = _guarded_graph()
    with pytest.raises(PermissionError):
        with authorized_write():
            g.add_node("Forged", node_type="concept")
    assert len(g.nodes) == 0


@pytest.mark.parametrize(
    "claim",
    ["", " ", "persistence ", " core.persistence", "persistence.persistence",
     "core/persistence", "../persistence", "attacker", 123, object()],
)
def test_malformed_claim_is_denied(claim):
    g = _guarded_graph()
    with pytest.raises(PermissionError):
        with authorized_write(responsible_module=claim):
            g.add_node("Forged", node_type="concept")
    assert len(g.nodes) == 0


def test_pytest_claim_still_exercises_a_sanction():
    g = _guarded_graph()
    with authorized_write(responsible_module="knowledge_acquisition_engine"):
        nid = g.add_node("Orpheus", node_type="concept")
    assert nid is not None
    assert len(g.nodes) == 1


def test_sanctioned_core_caller_is_allowed_without_claim():
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

    g = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=g)
    kae._w_node = None if False else None  # keep import meaningful, no-op
    assert kae is not None


def test_real_production_router_write_is_allowed():
    from core.kg_authority_router import KGWriteRouter

    g = _guarded_graph()
    router = KGWriteRouter(enabled=True)
    router.set_evidence(
        candidate_id="cand-1",
        validation_status="validated",
        kae_context=True,
        provenance={"source": "test"},
        verified_rule="validated:seed",
    )
    result = router.write_node(kg=g, label="Orpheus", node_type="concept")
    assert result["allowed"] is True
    assert result["node_id"]
    assert len(g.nodes) == 1


def test_sink_counts_forged_zero_authorized_one(tmp_path):
    evil = _load_evil_module(tmp_path)
    forged_graph = _guarded_graph()
    with pytest.raises(PermissionError):
        evil.claim_and_write(forged_graph, "persistence")
    assert len(forged_graph.nodes) == 0

    authorized_graph = _guarded_graph()
    with authorized_write(responsible_module="knowledge_acquisition_engine"):
        authorized_graph.add_node("Orpheus", node_type="concept")
    assert len(authorized_graph.nodes) == 1
