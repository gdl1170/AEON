"""M7 — FASE M7.3: error contract sugli endpoint critici.

Regola: un input invalido su un endpoint critico deve produrre un 4xx
deterministico (422/400/404/401/403), MAI un 500. Un 500 da input invalido è
un FAIL (I-R4).
"""

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


# ── /ask ───────────────────────────────────────────────────────────────────
def test_ask_empty_question(client):
    # E-CONTRACT-002: input vuoto accettato (lenient) → 200 con risposta
    # gap-aware, non 422 e mai 500. Documentato in ERROR_CONTRACT_MATRIX.
    r = client.post("/api/v1/ask", json={"question": ""})
    assert r.status_code == 200
    assert r.json()["answer"]


def test_ask_missing_question(client):
    # question è required nel modello → 422.
    r = client.post("/api/v1/ask", json={})
    assert r.status_code == 422


def test_ask_wrong_type(client):
    r = client.post("/api/v1/ask", json={"question": 42})
    assert r.status_code == 422


def test_ask_oversized_question_rejected(client):
    # F07 (P2): AskRequest.question era unbounded (DoS/memory vector). Bounded
    # a max_length=8192, parity con ConversationTurn.content.
    r = client.post("/api/v1/ask", json={"question": "a" * 8193})
    assert r.status_code == 422
    r_boundary = client.post("/api/v1/ask", json={"question": "a" * 8192})
    assert r_boundary.status_code == 200


def test_ask_oversized_context_turn_rejected(client):
    r = client.post(
        "/api/v1/ask",
        json={"question": "ok", "conversation_context": [{"role": "user", "content": "b" * 8193}]},
    )
    assert r.status_code == 422


def test_ask_invalid_neural_lm(client):
    r = client.post("/api/v1/ask", json={"question": "hello", "neural_lm": "si"})
    assert r.status_code == 422


# ── auth ───────────────────────────────────────────────────────────────────
def test_login_missing_fields(client):
    r = client.post("/api/v1/auth/login", json={})
    assert r.status_code in (400, 422)


def test_login_wrong_type(client):
    r = client.post("/api/v1/auth/login", json={"username": 5, "password": []})
    assert r.status_code in (400, 422)


# ── files ──────────────────────────────────────────────────────────────────
def test_upload_batch_empty(client):
    r = client.post("/api/v1/files/upload-batch", files={})
    assert r.status_code in (400, 422)


def test_workdir_relative_path(client):
    r = client.post("/api/v1/files/work-dir", json={"path": "relative/path"})
    assert r.status_code == 400


# ── web ────────────────────────────────────────────────────────────────────
def test_web_remove_source_missing_url(client):
    r = client.delete("/api/v1/web/sources")
    assert r.status_code == 422


def test_web_remove_source_unknown(client):
    r = client.delete("/api/v1/web/sources", params={"url": "https://never-used-m7.example"})
    assert r.status_code == 404


def test_web_schedule_invalid_interval(client):
    r = client.post("/api/v1/web/schedule", json={"interval": 5, "countries": ["IT"]})
    assert r.status_code in (400, 422)


# ── lineage ────────────────────────────────────────────────────────────────
def test_lineage_birth_missing_fields(client):
    # E-CONTRACT-002: body vuoto → 200 con default (lenient), mai 500.
    r = client.post("/api/v1/lineage/birth", json={})
    assert r.status_code == 200


def test_lineage_compare_missing_ids(client):
    r = client.get("/api/v1/lineage/compare/a/b")
    assert r.status_code == 200 or 400 <= r.status_code < 500


def test_lineage_export_unknown(client):
    r = client.post("/api/v1/lineage/export/definitely-missing-id-xyz")
    assert r.status_code == 404


# ── algebra ────────────────────────────────────────────────────────────────
def test_algebra_integrate_missing(client):
    # E-CONTRACT-002: body vuoto → 200 delta-zero (inerte), mai 500.
    r = client.post("/api/v1/algebra/integrate", json={})
    assert r.status_code == 200


# ── kacf ───────────────────────────────────────────────────────────────────
def test_kacf_acquire_missing(client):
    r = client.post("/api/v1/kacf/acquire", json={})
    assert r.status_code in (400, 422)


def test_kacf_implement_capability_missing(client):
    r = client.post("/api/v1/kacf/implement-capability", json={})
    assert r.status_code in (400, 422)


# ── feedback ───────────────────────────────────────────────────────────────
def test_feedback_invalid_rating(client):
    r = client.post("/api/v1/feedback", json={"question_id": "x", "rating": 99})
    assert r.status_code in (400, 422)


# ── hypothesis / reality ───────────────────────────────────────────────────
def test_hypothesis_test_missing(client):
    r = client.post("/api/v1/hypothesis/test", json={})
    assert r.status_code in (400, 422)


# ── concept ────────────────────────────────────────────────────────────────
def test_concept_create_missing(client):
    r = client.post("/api/v1/concept/create", json={})
    assert r.status_code in (400, 422)


# ── dcf/aeml ───────────────────────────────────────────────────────────────
def test_aeml_export_read_missing_id(client):
    r = client.get("/api/v1/dcf/aeml/export/read", params={})
    assert r.status_code in (400, 422)


# ── snapshot preview ───────────────────────────────────────────────────────
def test_snapshot_preview_unknown(client):
    r = client.get("/api/v1/snapshots/definitely-missing/zzz/preview")
    assert r.status_code in (404, 422)


# ── error shape ────────────────────────────────────────────────────────────
def test_error_body_has_detail(client):
    r = client.get("/api/v1/snapshots/definitely-missing/zzz/preview")
    assert r.status_code >= 400
    body = r.json()
    assert isinstance(body, dict)
    assert "detail" in body


def test_404_unknown_path(client):
    r = client.get("/api/v1/this/route/does/not/exist")
    assert r.status_code == 404
