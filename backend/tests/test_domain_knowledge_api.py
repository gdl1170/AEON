"""Domain knowledge & composition API tests."""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    from core.state_manager import get_state
    from main import app  # noqa: F401  (import first: may restore state from disk)

    sm = get_state()
    # Seed real knowledge about Python so the endpoints have something real
    emb = sm.engine.embed_text("Python è un linguaggio di programmazione")
    import time as _t

    from core.evolutionary_memory import KnowledgeItem
    item = KnowledgeItem(
        id="dk_test_py", content="Python è un linguaggio di programmazione",
        embedding=emb, confidence=0.99, creation_time=_t.time(),
        last_access=_t.time(), access_count=999, source="test")
    sm.memory.consolidated.add(item)

    return TestClient(app)


class TestDomainProfile:
    def test_domain_profile(self, client):
        res = client.get("/api/v1/knowledge/domain/Python")
        assert res.status_code == 200
        body = res.json()
        assert body["domain"] == "Python"
        assert "profile" in body
        assert "report" in body
        assert body["profile"]["name"] == "Python"
        assert "confidence" in body["profile"]

    def test_domain_evolution(self, client):
        res = client.get("/api/v1/knowledge/domain/Python/evolution")
        assert res.status_code == 200
        body = res.json()
        assert "domain" in body
        assert "report" in body


class TestCompose:
    def test_compose_course_requires_verified_knowledge(self, client):
        res = client.post("/api/v1/knowledge/compose",
                          json={"domain": "Python", "kind": "course"})
        assert res.status_code == 200
        body = res.json()
        assert body["artifact"]["kind"] == "course"
        # Memory alone must not unlock composition: the KnowledgeState gate
        # requires acquisition, validation and consolidation evidence.
        assert body["artifact"]["confidence"] == 0.0
        assert "conoscenza verificata" in body["text"]

    def test_compose_explanation(self, client):
        res = client.post("/api/v1/knowledge/compose",
                          json={"domain": "Python", "kind": "explanation"})
        assert res.status_code == 200
        assert res.json()["artifact"]["kind"] == "explanation"

    def test_compose_synthesis(self, client):
        res = client.post("/api/v1/knowledge/compose",
                          json={"domain": "Python", "kind": "synthesis"})
        assert res.status_code == 200
        assert res.json()["artifact"]["kind"] == "synthesis"

    def test_compose_requires_domain(self, client):
        res = client.post("/api/v1/knowledge/compose", json={"kind": "course"})
        assert res.status_code == 400

    def test_compose_invalid_kind(self, client):
        res = client.post("/api/v1/knowledge/compose",
                          json={"domain": "X", "kind": "bogus"})
        assert res.status_code == 400
