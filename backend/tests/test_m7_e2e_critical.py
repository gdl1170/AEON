"""M7 — FASE M7.2: E2E degli endpoint critici realmente consumati dal frontend.

Per ogni endpoint della matrice critica si verifica il comportamento reale via
TestClient: status code e schema minimo della risposta. Read-path e auth sono
esercitati con la configurazione di sviluppo (auth middleware passa). Gli
endpoint con dependency ``require_poweruser`` sono coperti in M7.6.
"""

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


# ── Health / system ────────────────────────────────────────────────────────
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)
    assert "status" in data


def test_docs_served(client):
    r = client.get("/docs")
    assert r.status_code == 200


def test_openapi_contains_critical_paths(client):
    spec = client.get("/openapi.json").json()
    assert "/api/v1/ask" in spec["paths"]
    assert "/api/v1/auth/login" in spec["paths"]
    assert "/api/v1/lineage/snapshots" in spec["paths"]


def test_system_process_info(client):
    r = client.get("/api/v1/system/process-info")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)


# ── Auth ───────────────────────────────────────────────────────────────────
def test_auth_login_invalid_credentials(client):
    r = client.post("/api/v1/auth/login", json={"username": "m7_user", "password": "wrong"})
    assert r.status_code == 401


# ── Core read state ────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/aeon/cognitive_state",
        "/api/v1/evolution",
        "/api/v1/evolution/cei",
        "/api/v1/progression/state",
        "/api/v1/runtime/state",
        "/api/v1/internal/thoughts",
        "/api/v1/network",
        "/api/v1/network/activation",
        "/api/v1/concept/graph",
        "/api/v1/neurons/activity",
        "/api/v1/network/dynamics",
        "/api/v1/memory",
        "/api/v1/memory/state",
        "/api/v1/knowledge-graph/summary",
        "/api/v1/ontology/summary",
        "/api/v1/observatory/state",
        "/api/v1/observatory/metrics",
        "/api/v1/reality/state",
        "/api/v1/validation/state",
        "/api/v1/learning/stats",
        "/api/v1/substrate/state",
        "/api/v1/cognitive/vocabulary",
        "/api/v1/identity/state",
        "/api/v1/dcf/aeml/status",
        "/api/v1/bootstrap/status",
        "/api/v1/lineage/birth-options",
        "/api/v1/snapshots/categories",
        "/api/v1/lineage/snapshots",
        "/api/v1/files",
        "/api/v1/files/work-dir",
        "/api/v1/web/status",
        "/api/v1/web/countries",
        "/api/v1/web/sources",
        "/api/v1/kacf/status",
        "/api/v1/fabric/status",
        "/api/v1/cognitive/transparency",
        "/api/v1/cognitive/transparency/stats",
        "/api/v1/concept/state",
        "/api/v1/concept/emergent",
        "/api/v1/concept/history",
        "/api/v1/learning/events",
        "/api/v1/cognitive/explorer/self-dashboard",
        "/api/v1/evolution/summary",
        "/api/v1/evolution/timeline",
        "/api/v1/evolution/concepts",
        "/api/v1/observatory/timeline",
        "/api/v1/observatory/cei/history",
        "/api/v1/validation/report",
        "/api/v1/validation/history",
        "/api/v1/knowledge/confidence",
        "/api/v1/language/acquisition-state",
        "/api/v1/semantic-language/state",
        "/api/v1/accf/thinking/live",
        "/api/v1/accf/telling/feed",
        "/api/v1/accf/thinking/workspaces",
        "/api/v1/accf/thinking/experiments",
        "/api/v1/accf/thinking/reflections",
        "/api/v1/accf/telling/discoveries",
        "/api/v1/accf/telling/evolution",
        "/api/v1/accf/telling/story",
    ],
)
def test_critical_get_200(client, path):
    r = client.get(path)
    assert r.status_code == 200, f"{path} → {r.status_code}: {r.text[:300]}"


# ── Critical mutations ─────────────────────────────────────────────────────
def test_files_workdir_roundtrip(client):
    # M9 (E-CONTRACT-001): empty path = reset to DEFAULT_UPLOAD_DIR (200);
    # setting a real absolute path → 200.
    r = client.post("/api/v1/files/work-dir", json={"path": ""})
    assert r.status_code == 200
    assert r.json().get("status") == "reset"
    r = client.post("/api/v1/files/work-dir", json={"path": "/tmp"})
    assert r.status_code == 200


def test_dcf_status_when_not_initialized(client):
    # DCF engine non inizializzato in test → 503 documentato (stesso contratto
    # di /dcf/start in M6). Il frontend (dcfService:77) tratta 503 come stato.
    r = client.get("/api/v1/dcf/status")
    assert r.status_code == 503
    assert "detail" in r.json()


def test_memory_consolidate(client):
    r = client.post("/api/v1/memory/consolidate")
    assert r.status_code == 200


def test_validation_stop_idempotent(client):
    r = client.post("/api/v1/validation/stop")
    assert r.status_code in (200, 409)


def test_web_stop(client):
    r = client.post("/api/v1/web/stop")
    assert r.status_code == 200


def test_bootstrap_create_snapshot(client):
    r = client.post("/api/v1/bootstrap/create-snapshot")
    assert r.status_code == 200


def test_lineage_snapshots_list_schema(client):
    r = client.get("/api/v1/lineage/snapshots")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, (list, dict))


def test_feedback_roundtrip(client):
    r = client.post("/api/v1/feedback", json={"question_id": "m7-probe", "rating": 3})
    assert r.status_code == 200
