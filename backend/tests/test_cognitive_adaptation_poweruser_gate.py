"""CA-8 regressione — gate poweruser sulla POST /api/v1/cognitive-adaptation/reconstruct.

Pattern consolidato: Depends(require_poweruser) per-route. Solo la route ADMIN
del modulo; ricostruzione usa il persistent Source Continuum (source inesistente
-> 404, engine non wired -> 503, entrambi post-gate).
"""

from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_ca" if role == "poweruser" else "mario_ca", role)


def test_ca_reconstruct_denies_user():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/cognitive-adaptation/reconstruct",
                      json={"source_id": "src", "concept": "x", "max_units": 3},
                      headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403


def test_ca_reconstruct_allows_poweruser():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/cognitive-adaptation/reconstruct",
                      json={"source_id": "src", "concept": "x", "max_units": 3},
                      headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), f"gate non superato: {resp.status_code}"


def test_ca_reconstruct_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/cognitive-adaptation/reconstruct",
                      json={"source_id": "src", "concept": "x", "max_units": 3})
        assert resp.status_code == 401
