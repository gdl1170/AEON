"""ONT-8 regressione — gate poweruser sulle 9 route mutanti /api/v1/ontology/*.

Pattern consolidato (b19dddb1 / b8e28f20 / 2d3b95ba / f2178ef2):
Depends(require_poweruser) per-route. In dev-parity la dependency è il gate
autoritativo; in produzione i prefissi /ontology/ e /knowledge-graph/ restano
in POWER_ONLY_PREFIXES (middleware = defense-in-depth).

Le 9 route ADMIN (grid): POST entity, POST concept, POST relate, DELETE node,
POST knowledge-graph/node, POST knowledge-graph/edge, POST kg/query,
DELETE kg/node, DELETE kg/edge. Particolari rollout:
- kg/node e kg/edge scrivono nel KG solo tramite KAE (_sm.acquisition.*):
  con nodi/edge inesistenti l'handler valida prima (400) o risponde 503 se il
  percorso KAE non è disponibile -> post-gate accettati 200/400/404/503.
- relate con id inesistenti -> 400. delete di id inesistenti -> 404.
- procedures/adaptations NON sono nel grid ADMIN e restano fuori scope.
"""

import pytest
from fastapi.testclient import TestClient

import main
from core.auth import create_token


def _token(role: str) -> str:
    return create_token("admin_onto" if role == "poweruser" else "mario_onto", role)


ADMIN_ONTOLOGY_POSTS = [
    ("POST", "/api/v1/ontology/entity", {"name": "x", "entity_type": "custom", "description": "", "confidence": 0.5, "source": "manual", "aliases": []}, None),
    ("POST", "/api/v1/ontology/concept", {"name": "y", "concept_type": "custom", "description": "", "confidence": 0.5, "source": "manual", "aliases": []}, None),
    ("POST", "/api/v1/ontology/relate", {"source_id": "s", "target_id": "t", "relation_type": "is_a", "weight": 1.0, "confidence": 0.7, "evidence": []}, None),
    ("DELETE", "/api/v1/ontology/node/nope", None, None),
    ("POST", "/api/v1/knowledge-graph/node", {"label": "x", "node_type": "concept", "description": "", "confidence": 0.5, "source": "manual"}, None),
    ("POST", "/api/v1/knowledge-graph/edge", {"source_id": "s", "target_id": "t", "relation_type": "is_a", "confidence": 0.7, "evidence": []}, None),
    ("POST", "/api/v1/knowledge-graph/query", {"query_type": "neighbors", "params": {"node_id": "n"}}, None),
    ("DELETE", "/api/v1/knowledge-graph/node/nope", None, None),
    ("DELETE", "/api/v1/knowledge-graph/edge/nope", None, None),
]

_IDS = [f"{m}{p}" for m, p, _, _ in ADMIN_ONTOLOGY_POSTS]


@pytest.mark.parametrize("method,path,body,params", ADMIN_ONTOLOGY_POSTS, ids=_IDS)
def test_ontology_admin_denies_user(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('user')}"})
        assert resp.status_code == 403, f"utente base NON gated su {method} {path}: {resp.status_code}"


@pytest.mark.parametrize("method,path,body,params", ADMIN_ONTOLOGY_POSTS, ids=_IDS)
def test_ontology_admin_allows_poweruser(method, path, body, params):
    with TestClient(main.app) as c:
        resp = c.request(method, path, json=body, params=params,
                         headers={"Authorization": f"Bearer {_token('poweruser')}"})
        assert resp.status_code not in (401, 403), (
            f"gate non superato da poweruser su {path}: {resp.status_code}"
        )


def test_ontology_entity_no_token_denied():
    with TestClient(main.app) as c:
        resp = c.post("/api/v1/ontology/entity", json={"name": "x"})
        assert resp.status_code == 401
