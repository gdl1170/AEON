"""The same quantity has the same value in every section, and polled routes are light.

Measured on 2026-12-23 with the UI open on the full graph (3,163 nodes): the
narration panel said knowledge base 0, the cognitive panel 0 nodes, the growth
index was always 0, and the panels downloaded 10-14 MB on every refresh.
"""
import types

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def api():
    import main
    from core.state_manager import get_state

    sm = get_state()
    with TestClient(main.app, base_url="http://127.0.0.1") as client:
        rec = sm.source_continuum.register_source(
            origin="live.txt", source_type="file",
            content="Zorblax è un linguaggio di programmazione.\n\nIl Zorblax usa Python.")
        sid = rec if isinstance(rec, str) else rec.source_id
        sm.source_continuum.process_source(sid)
        yield types.SimpleNamespace(sm=sm, get=lambda p: client.get("/api/v1" + p).json())


def test_every_section_reports_the_graph_size(api):
    nodes, edges = len(api.sm.knowledge_graph.nodes), len(api.sm.knowledge_graph.edges)
    assert nodes > 0
    told = api.get("/accf/telling/evolution")
    assert (told["knowledge_base_size"], told["relations_count"]) == (nodes, edges)
    validation = api.get("/evolution")["knowledge_validation"]
    assert validation["total_nodes"] == nodes
    counts = api.get("/observatory/v2/state")["metrics"]["candidates"]
    assert validation["status_distribution"]["validated"] == counts["validated"] > 0


def test_growth_index_is_the_measured_one(api):
    value = api.get("/observatory/cei")["value"]
    assert value > 0
    state = api.get("/observatory/v2/state")
    assert state["growth"]["cgi"] == pytest.approx(value, abs=0.05) != 0


def test_identity_panel_uses_the_shared_stability(api):
    for report in (api.get("/identity/state")["self_awareness_report"], api.get("/identity/report")["report"]):
        assert report["identity_stability"] == round(api.sm.state.identity_stability, 4)
        assert report["confidence_calibration"] is None  # no evaluation yet


def test_episodic_events_are_counted(api):
    api.sm.episodic_memory.record("user_question", "prova")
    assert api.get("/memory/state")["episodic_events"] == api.sm.episodic_memory.stats()["total"] > 0


def test_source_list_does_not_carry_the_documents(api):
    row = next(s for s in api.get("/source-evolution/sources") if s["origin"] == "live.txt")
    assert "units" not in row and "processing_history" not in row
    assert row["total_units"] >= 1


def test_dynamics_can_send_only_the_strongest_connections(api):
    full = api.get("/network/dynamics")
    top = api.get("/network/dynamics?top=3")
    assert len(full["connections"]) == full["total"] == top["total"] > 3
    best = sorted((c["weight"] for c in full["connections"]), reverse=True)[:3]
    assert [c["weight"] for c in top["connections"]] == best


def test_cognitive_graph_is_bounded_and_says_so(api):
    full = api.get("/cognitive-graph/state?limit=0")
    cut = api.get("/cognitive-graph/state?limit=3")
    assert len(cut["nodes"]) == cut["summary"]["shown_nodes"] == 3 < len(full["nodes"])
    assert cut["summary"]["node_count"] == len(full["nodes"])
    ids = {n["id"] for n in cut["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in cut["edges"])


def test_learned_report_is_recomputed_only_when_knowledge_changes(api, monkeypatch):
    from core import knowledge_query_service as kqs

    calls = []
    real = kqs.KnowledgeQueryService.aggregate
    monkeypatch.setattr(kqs.KnowledgeQueryService, "aggregate",
                        lambda self, **k: calls.append(1) or real(self, **k))
    first = api.get("/knowledge/what-i-learned")
    assert api.get("/knowledge/what-i-learned") == first
    assert len(calls) <= 1
    node = next(n for n in api.sm.knowledge_graph.nodes.values() if n.verified)
    node.verified = False
    try:
        after = api.get("/knowledge/what-i-learned")
    finally:
        node.verified = True
    assert after["nodi_verificati"] == first["nodi_verificati"] - 1
    assert after["evidenza"] is not None and len(calls) >= 1


def test_indexed_conflict_report_equals_the_full_scan(api):
    from api.routes.knowledge import _IndexedAssessor
    from core.conflict_semantics_report import conflict_bucket_report

    acq = api.sm.acquisition
    kw = dict(kg=api.sm.knowledge_graph, candidates=acq.candidates)
    assert acq.candidates.all()
    assert conflict_bucket_report(acquisition=_IndexedAssessor(acq), **kw) == \
        conflict_bucket_report(acquisition=acq, **kw)
