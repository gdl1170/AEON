"""Anchored neurons align with the KG as soon as the KAE validates a relation.

AEON evolves while it runs: there is no "next boot" at which the neural layer
catches up. A relation consolidated through the public pipeline must anchor its
two concepts to neurons, and wire them, in the same request.

Isolation: the per-module epoch of ``conftest`` (SAVE_PATH redirected), seeded
with a COPY of the live canonical, ``main`` booted over it.
"""
from __future__ import annotations

import os
import shutil

import pytest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
CONCEPT = "Velkoria"


def _anchored(engine, label):
    key = label.casefold()
    return [n for n in engine.neurons.values()
            if str(getattr(n, "concept_anchor", "") or "").casefold() == key]


@pytest.fixture(scope="module")
def run():
    import core.persistence as persistence

    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    shutil.copyfile(CANONICAL_LIVE, persistence.SAVE_PATH)

    from fastapi.testclient import TestClient  # noqa: E402

    import main as m  # noqa: E402
    from api.routes._shared import _sm  # noqa: E402

    out = {}
    with TestClient(m.app) as client:
        engine = _sm.engine
        assert _sm.knowledge_graph.find_node(CONCEPT) is None
        out["before"] = len(_anchored(engine, CONCEPT))
        out["neurons_before"] = len(engine.neurons)
        reg = client.post("/api/v1/source-continuum/register", json={
            "origin": "velkoria_notes.md", "source_type": "file",
            "units": ["Velkoria è un linguaggio di programmazione."]})
        assert reg.status_code == 200, reg.text[:300]
        sid = reg.json()["source_id"]
        proc = client.post(f"/api/v1/source-continuum/sources/{sid}/process",
                           json={"max_units": 1, "reason": "initial_acquisition"})
        assert proc.status_code == 200, proc.text[:300]
        out["report"] = proc.json()
        kg = _sm.knowledge_graph
        node = kg.find_node(CONCEPT)
        out["node"] = node is not None
        anchored = _anchored(engine, CONCEPT)
        out["after"] = len(anchored)
        out["neurons_after"] = len(engine.neurons)
        out["state_neuron_count"] = _sm.state.neuron_count
        # the other endpoint of the validated relation
        others = []
        if node is not None:
            for e in kg.edges:
                if node.id in (e.source_id, e.target_id):
                    other = kg.nodes.get(e.target_id if e.source_id == node.id else e.source_id)
                    if other is not None:
                        others.append(other.label)
        out["others"] = others
        _ids = {n.id for n in anchored}
        out["wired_to_other"] = any(
            c.target_id in {m2.id for o in others for m2 in _anchored(engine, o)}
            for n in anchored for c in n.connections)
    return out


def test_relation_is_validated_through_the_public_pipeline(run):
    assert run["report"].get("validated", 0) >= 1, run["report"]
    assert run["node"]


def test_concept_is_anchored_in_the_same_request(run):
    assert run["before"] == 0
    assert run["after"] == 1


def test_anchored_neuron_is_wired_to_the_related_concept(run):
    assert run["others"], "no validated relation reached the KG"
    assert run["wired_to_other"]


def test_state_counters_follow_the_engine(run):
    assert run["state_neuron_count"] == run["neurons_after"]
