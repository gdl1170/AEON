from __future__ import annotations

"""Integration tests for key API endpoints.

Run with: pytest tests/test_integration.py -v
"""

import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "alive"
    assert data["system"] == "AEON"


def test_api_state():
    resp = client.get("/api/v1/state")
    assert resp.status_code == 200
    data = resp.json()
    assert "system_state" in data
    assert "cognitive" in data


def test_api_memory():
    resp = client.get("/api/v1/memory")
    assert resp.status_code == 200


def test_api_network():
    resp = client.get("/api/v1/network")
    assert resp.status_code == 200


def test_api_cognitive_state():
    resp = client.get("/api/v1/aeon/cognitive_state")
    assert resp.status_code == 200
    data = resp.json()
    assert "autonomy_level" in data
    assert "total_neurons" in data


def test_api_bootstrap_status():
    resp = client.get("/api/v1/bootstrap/status")
    assert resp.status_code == 200


def test_api_lineage_snapshots():
    resp = client.get("/api/v1/lineage/snapshots")
    assert resp.status_code == 200


def test_api_observatory_state():
    resp = client.get("/api/v1/observatory/state")
    assert resp.status_code == 200


def test_api_files_list():
    resp = client.get("/api/v1/files")
    assert resp.status_code == 200


def test_api_evolution():
    resp = client.get("/api/v1/evolution")
    assert resp.status_code == 200


def test_api_kacf_items():
    resp = client.get("/api/v1/kacf/items")
    assert resp.status_code == 200


def test_api_language_state():
    resp = client.get("/api/v1/language/state")
    assert resp.status_code == 200


def test_api_identity_state():
    resp = client.get("/api/v1/identity/state")
    assert resp.status_code == 200


def test_api_validation_state():
    resp = client.get("/api/v1/validation/state")
    assert resp.status_code == 200


def test_api_fabric_status():
    resp = client.get("/api/v1/fabric/status")
    assert resp.status_code == 200


def test_api_runtime_state():
    resp = client.get("/api/v1/runtime/state")
    assert resp.status_code == 200


def test_api_neurons_activity():
    resp = client.get("/api/v1/neurons/activity")
    assert resp.status_code == 200


def test_api_network_dynamics():
    resp = client.get("/api/v1/network/dynamics")
    assert resp.status_code == 200


def test_api_internal_thoughts():
    resp = client.get("/api/v1/internal/thoughts")
    assert resp.status_code == 200


def test_api_stream_state():
    resp = client.get("/api/v1/stream/state")
    assert resp.status_code == 200


def test_api_capabilities():
    resp = client.get("/api/v1/capabilities")
    assert resp.status_code == 200


def test_api_algebra_state():
    resp = client.get("/api/v1/algebra/state")
    assert resp.status_code == 200


def test_api_snapshots():
    resp = client.get("/api/v1/snapshots")
    assert resp.status_code == 200


def test_api_substrate_state():
    resp = client.get("/api/v1/substrate/state")
    assert resp.status_code == 200


def test_api_education_state():
    resp = client.get("/api/v1/education/state")
    assert resp.status_code == 200


def test_api_metrics():
    resp = client.get("/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_requests" in data
    assert "cache" in data


def test_api_reset_requires_confirm():
    """Reset should fail without confirm=true.

    The endpoint is poweruser-only, so unauthenticated callers are rejected by
    the auth middleware (401/403) before the confirm validation (400).
    """
    resp = client.post("/api/v1/reset")
    assert resp.status_code in (400, 401, 403)
    data = resp.json()
    assert "error" in data or "detail" in data


def test_reset_with_auth_key():
    """If AEON_API_KEY is set, X-API-Key header is required."""
    import os
    key = os.environ.get("AEON_API_KEY", "")
    if not key:
        pytest.skip("AEON_API_KEY not set")
    # Without key
    resp = client.post("/api/v1/reset?confirm=true")
    assert resp.status_code in (401,)
    # With key
    resp = client.post("/api/v1/reset?confirm=true", headers={"X-API-Key": key})
    assert resp.status_code == 200
