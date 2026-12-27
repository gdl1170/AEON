"""EPIC G — Experimental answer mode (read-only, default OFF).

Prova che la modalità sperimentale:
  - è DISATTIVATA di default (404; il percorso canonico resta l'unico attivo);
  - è realmente INVOCABILE quando abilitata (endpoint HTTP reale);
  - è ancorata al KG *consolidato* (eligibility dichiarata, non "esiste nel
    grafo quindi è vero") e collega ogni claim alle sue evidenze;
  - astiene onestamente quando le evidenze consolidate non bastano;
  - è deterministica su chiamate ripetute;
  - non tocca il canonical state / users.json (GATE1).

Isolamento: si riusa l'epoch per-modulo del conftest (`_aeon_state_isolation`)
e si semina `<epoch>/state.json` con una COPIA del canonical, poi si boota
`main` (lifespan restore), come le probe certificate.
"""

import hashlib
import os
import shutil

import pytest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")
FLAG = "AEON_EXPERIMENTAL_ANSWER"
MODE = "evidence_grounded_validated"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@pytest.fixture(scope="module")
def _booted():
    """Seed the module epoch with the canonical copy and boot main ONCE."""
    import core.persistence as persistence

    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    with open(CANONICAL_LIVE, "rb") as src, open(persistence.SAVE_PATH, "wb") as dst:
        shutil.copyfileobj(src, dst)

    canon_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    from fastapi.testclient import TestClient

    import main as m

    with TestClient(m.app) as client:
        yield {
            "client": client,
            "canon_before": canon_before,
            "users_before": users_before,
        }


def _ask(client, question):
    return client.post("/api/v1/experimental/ask", json={"question": question})


def test_experimental_disabled_by_default(_booted):
    """Flag absent → the experimental endpoint is explicitly unavailable."""
    prev = os.environ.pop(FLAG, None)
    try:
        r = _ask(_booted["client"], "cos'è il Python?")
        assert r.status_code == 404, r.text
    finally:
        if prev is not None:
            os.environ[FLAG] = prev


def test_experimental_enabled_is_invocable_and_structured(_booted):
    os.environ[FLAG] = "1"
    try:
        r = _ask(_booted["client"], "cos'è il Python?")
    finally:
        os.environ.pop(FLAG, None)
    assert r.status_code == 200, r.text
    b = r.json()
    for k in (
        "status", "answer_mode", "answer", "confidence",
        "claims", "assembled", "retrieved", "verification",
        "abstention", "provenance", "counts", "eligibility",
    ):
        assert k in b, f"missing key {k}"
    assert b["mode_experimental"] == MODE
    assert b["provenance"]["coverage"] == "claim -> evidence -> KG"


def test_experimental_declares_its_eligibility_policy(_booted):
    os.environ[FLAG] = "1"
    try:
        b = _ask(_booted["client"], "cos'è il Python?").json()
    finally:
        os.environ.pop(FLAG, None)
    el = b["eligibility"]
    assert "verified" in el["node_policy"]
    assert "validated" in el["edge_policy"]
    assert el["nodes_total"] >= el["nodes_eligible"] >= 1
    assert el["edges_total"] >= el["edges_eligible"] >= 1


def test_experimental_grounds_claims_on_real_kg(_booted):
    """Every claim cites evidence ids that exist in the assembled evidence."""
    os.environ[FLAG] = "1"
    try:
        b = _ask(_booted["client"], "cos'è Ultimate Raspberry?").json()
    finally:
        os.environ.pop(FLAG, None)
    assembled_ids = {e["claim_id"] for e in b["assembled"]}
    assert b["claims"], "expected consolidated claims for Ultimate Raspberry"
    assert b["status"] == "VERIFIED"
    for c in b["claims"]:
        assert c["evidence"], f"claim without evidence: {c}"
        assert set(c["evidence"]) <= assembled_ids, (
            f"claim cites evidence not in the assembled set: {c}"
        )
    assert b["provenance"]["claim_ids"]
    assert b["provenance"]["evidence_ids"]


def test_experimental_abstains_when_evidence_is_insufficient(_booted):
    os.environ[FLAG] = "1"
    try:
        b = _ask(
            _booted["client"], "zqxv wumble riede plandorf quantistico inverso"
        ).json()
    finally:
        os.environ.pop(FLAG, None)
    assert b["status"] == "UNKNOWN", b
    assert not b["claims"], b
    assert b["abstention"].get("abstain") is True


def test_experimental_never_grounds_on_unconsolidated_fragments(_booted):
    """The concrete improvement: fragment nodes are NOT treated as verified.

    The question mentions only lexical fragments ('orientata','oggetti',
    'programmazione') that exist in the graph but were never consolidated.
    The experimental mode must NOT emit a VERIFIED claim out of them.
    """
    os.environ[FLAG] = "1"
    try:
        b = _ask(
            _booted["client"],
            "Python supporta la programmazione orientata agli oggetti?",
        ).json()
    finally:
        os.environ.pop(FLAG, None)
    assert b["status"] == "UNKNOWN", b
    assert not b["claims"], b
    for c in b["claims"]:
        assert "orientata" not in c["statement"]
        assert "oggetti" not in c["statement"]


def test_experimental_is_deterministic(_booted):
    os.environ[FLAG] = "1"
    try:
        b1 = _ask(_booted["client"], "cos'è il Python?").json()
        b2 = _ask(_booted["client"], "cos'è il Python?").json()
    finally:
        os.environ.pop(FLAG, None)
    assert b1 == b2  # to_dict has no timings → fully byte-stable


def test_experimental_does_not_touch_canonical(_booted):
    assert _sha256(CANONICAL_LIVE) == _booted["canon_before"]
    assert _sha256(USER_LIVE) == _booted["users_before"]
