from fastapi.testclient import TestClient


def test_health():
    from main import app
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "alive"


def test_ask():
    from main import app
    client = TestClient(app)
    resp = client.post("/api/v1/ask", json={"question": "hello"})
    assert resp.status_code == 200
    data = resp.json()
    assert "answer" in data
    assert "confidence" in data
    assert "verdict" in data


def test_state():
    from main import app
    client = TestClient(app)
    resp = client.get("/api/v1/state")
    assert resp.status_code == 200
    data = resp.json()
    assert "system_state" in data
    assert "cognitive" in data


def test_memory():
    from main import app
    client = TestClient(app)
    resp = client.get("/api/v1/memory")
    assert resp.status_code == 200
    data = resp.json()
    assert "ephemeral" in data
    assert "consolidated" in data


def test_evolution():
    from main import app
    client = TestClient(app)
    resp = client.get("/api/v1/evolution")
    assert resp.status_code == 200
    assert "system_state" in resp.json()


def test_network():
    from main import app
    client = TestClient(app)
    resp = client.get("/api/v1/network")
    assert resp.status_code == 200
    data = resp.json()
    assert "nodes" in data
    assert "edges" in data


def test_web_countries():
    from main import app
    client = TestClient(app)
    resp = client.get("/api/v1/web/countries")
    assert resp.status_code == 200
    assert "countries" in resp.json()


def _poweruser_headers():
    from core.auth import create_token
    return {"Authorization": f"Bearer {create_token('tester', 'poweruser')}"}


def test_web_scan():
    from main import app
    client = TestClient(app)
    resp = client.post(
        "/api/v1/web/scan",
        json={"query": "tech", "max_results": 2},
        headers=_poweruser_headers(),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "scan_id" in data
    assert len(data["articles"]) == 2


def test_files_list():
    from main import app
    client = TestClient(app)
    resp = client.get("/api/v1/files")
    assert resp.status_code == 200
    assert "files" in resp.json()


def test_upload_file():
    from main import app
    client = TestClient(app)
    resp = client.post("/api/v1/files/upload", files={"file": ("test.txt", b"hello aeon")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["name"] == "test.txt"


def test_upload_too_large():
    from main import app
    client = TestClient(app)
    large = b"x" * (51 * 1024 * 1024)
    resp = client.post("/api/v1/files/upload", files={"file": ("large.bin", large)})
    assert resp.status_code == 400


def test_reset():
    from main import app
    client = TestClient(app)
    resp = client.post(
        "/api/v1/reset?confirm=true",
        headers=_poweruser_headers(),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "reset_complete"


def test_feedback_invalid():
    from main import app
    client = TestClient(app)
    resp = client.post("/api/v1/feedback", json={"question_id": "q1", "rating": 99})
    assert resp.status_code == 400
