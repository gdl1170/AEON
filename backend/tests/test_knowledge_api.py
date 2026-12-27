from fastapi.testclient import TestClient

from main import app


def _client():
    return TestClient(app)


def test_knowledge_learn():
    resp = _client().post("/api/v1/knowledge/learn", json={
        "text": "FastAPI è un framework web per Python.\n"
                "FastAPI supporta la validazione automatica.\n"
                "FastAPI ha route e middleware.",
        "source": "api_learn.md",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["candidates_submitted"] >= 1
    assert data["candidates_duplicated"] == 0
    assert data["extracted_relations"] >= 1


def test_knowledge_concept_detail():
    resp = _client().get("/api/v1/knowledge/concepts/FastAPI")
    assert resp.status_code == 200
    data = resp.json()["concept"]
    assert data["exists"] is True
    assert data["name"] == "FastAPI"
    assert data["category"] == "concept"
    assert data["connections"] >= 2
    assert data["documents"] == ["file:api_learn.md"]


def test_knowledge_concept_missing_404():
    resp = _client().get("/api/v1/knowledge/concepts/GoLang")
    assert resp.status_code == 404
    assert "Non ho ancora appreso" in resp.json()["detail"]


def test_knowledge_concepts_list():
    resp = _client().get("/api/v1/knowledge/concepts")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert any(c["name"] == "FastAPI" for c in data["concepts"])


def test_knowledge_concepts_search():
    resp = _client().get("/api/v1/knowledge/concepts?q=fast")
    assert resp.status_code == 200
    assert any(c["name"] == "FastAPI" for c in resp.json()["concepts"])


def test_knowledge_consolidation():
    resp = _client().get("/api/v1/knowledge/consolidation")
    assert resp.status_code == 200
    data = resp.json()
    assert set(data["separation"]) == {"episodic", "semantic", "reasoning", "document", "tiers"}
    assert data["separation"]["semantic"]["concepts"] >= 1
    assert data["tiers"]["total_concepts"] >= 1


def test_knowledge_concept_relations():
    resp = _client().get("/api/v1/knowledge/concepts/FastAPI/relations")
    assert resp.status_code == 200
    data = resp.json()
    assert data["concept"] == "FastAPI"
    assert data["total"] >= 1
    assert any(r["relation_type"] == "is_a" for r in data["relations"])


def test_knowledge_concept_relations_missing_404():
    resp = _client().get("/api/v1/knowledge/concepts/GoLang/relations")
    assert resp.status_code == 404


def test_knowledge_self_memory():
    resp = _client().get("/api/v1/knowledge/self-memory")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert "tiers" in data
    row = data["self_memory"][0]
    for key in ("name", "type", "tier", "consolidation", "connections",
                "first_learned", "last_updated", "uses", "verified"):
        assert key in row
    assert any(r["name"] == "FastAPI" for r in data["self_memory"])


def test_knowledge_self_memory_tier_filter():
    resp = _client().get("/api/v1/knowledge/self-memory?tier=long_term")
    assert resp.status_code == 200
    data = resp.json()
    assert all(r["tier"] == "long_term" for r in data["self_memory"])


def test_knowledge_self_memory_query():
    resp = _client().get("/api/v1/knowledge/self-memory?q=fast")
    assert resp.status_code == 200
    data = resp.json()
    assert all("fast" in r["name"].lower() for r in data["self_memory"])
    assert any(r["name"] == "FastAPI" for r in data["self_memory"])
