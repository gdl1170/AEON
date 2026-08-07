"""Evolution Lens API tests — read-only observability endpoints."""

import pytest

from fastapi.testclient import TestClient

from core.cognitive_evolution_observatory import CognitiveEvolutionObservatory


@pytest.fixture(scope="module")
def client():
    from core.state_manager import get_state

    sm = get_state()
    obs = getattr(sm, "cognitive_evolution_observatory", None)
    if obs is not None:
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="termodinamica",
                   explanation="Concetto emerso dai pattern della memoria",
                   confidence=0.85, after_state={"label": "termodinamica"})
        obs.record(event_type="concept.relation_added", source="knowledge_graph",
                   concept="termodinamica",
                   after_state={"source": "termodinamica",
                                "target": "energia", "relation": "studia"})
    from main import app

    return TestClient(app)


class TestCognitiveExplorer:
    def test_timeline(self, client):
        res = client.get("/api/v1/cognitive/explorer/timeline")
        assert res.status_code == 200
        body = res.json()
        assert "timeline" in body
        assert "grouped_by_day" in body
        assert "snapshot" in body
        for entry in body["timeline"]:
            assert "id" not in entry  # never expose internal ids

    def test_concept_inspector(self, client):
        res = client.get("/api/v1/cognitive/explorer/concept/termodinamica")
        assert res.status_code == 200
        body = res.json()
        assert body["concept"] == "termodinamica"
        assert "relations" in body
        assert body.get("concept_id") is None

    def test_concept_not_found(self, client):
        res = client.get(
            "/api/v1/cognitive/explorer/concept/concetto_che_non_esiste_xyz")
        assert res.status_code == 404

    def test_evolution(self, client):
        res = client.get("/api/v1/cognitive/explorer/evolution/termodinamica")
        assert res.status_code == 200
        body = res.json()
        assert body["concept"] == "termodinamica"
        assert "maturity" in body
        assert "maturity_level" in body

    def test_reasoning_list(self, client):
        res = client.get("/api/v1/cognitive/explorer/reasoning")
        assert res.status_code == 200
        assert "total" in res.json()

    def test_memory_lineage(self, client):
        res = client.get(
            "/api/v1/cognitive/explorer/memory-lineage/oggetto_inesistente_123")
        assert res.status_code == 200
        assert res.json()["found"] is False

    def test_graph(self, client):
        res = client.get("/api/v1/cognitive/explorer/graph")
        assert res.status_code == 200
        body = res.json()
        assert "nodes" in body and "edges" in body

    def test_self_dashboard(self, client):
        res = client.get("/api/v1/cognitive/explorer/self-dashboard")
        assert res.status_code == 200
        body = res.json()
        assert "timeline_grouped" in body
        assert "summary" in body

    def test_debug_requires_flag(self, client):
        assert client.get("/api/v1/cognitive/explorer/debug").status_code == 403
        res = client.get("/api/v1/cognitive/explorer/debug?debug=true")
        assert res.status_code == 200
        assert "traces" in res.json()


class TestEvolutionLens:
    def test_summary(self, client):
        res = client.get("/api/v1/evolution/summary")
        assert res.status_code == 200
        body = res.json()
        for key in ("knowledge_growth", "new_concepts", "strengthened_concepts",
                    "forgotten_concepts", "new_relations", "uncertainties",
                    "open_questions"):
            assert key in body
        assert "spiegazione" not in body
        assert "explanation" in body

    def test_concepts(self, client):
        res = client.get("/api/v1/evolution/concepts")
        assert res.status_code == 200
        assert "concepts" in res.json()

    def test_concept_detail(self, client):
        res = client.get("/api/v1/evolution/concept/termodinamica")
        assert res.status_code == 200
        body = res.json()
        assert "evolution" in body
        assert "explain" in body

    def test_timeline(self, client):
        res = client.get("/api/v1/evolution/timeline")
        assert res.status_code == 200
        body = res.json()
        assert "timeline" in body
        assert "grouped_by_day" in body

    def test_explain(self, client):
        res = client.get("/api/v1/evolution/explain/termodinamica")
        assert res.status_code == 200
        body = res.json()
        assert body["known"] is True
        assert "provenance" in body
        assert body["provenance"]
