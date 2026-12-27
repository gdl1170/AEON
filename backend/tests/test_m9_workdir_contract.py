"""M9 — work-dir reset contract (E-CONTRACT-001 formalizzato).

Contratto M9 (design §7, Opzione A):

    POST /api/v1/files/work-dir
      {"path": ""}     → 200 {"status": "reset", "path": DEFAULT_UPLOAD_DIR}
      {"path": "   "}  → 200 reset (stesso)
      path relativo    → 400 "Path must be absolute"
      path assoluto    → 200 {"status": "ok", "path": normalized}

Il reset NON cancella/sposta file né metadata; i byte fisici nel precedente
upload_dir restano intatti; il nuovo upload_dir è persistito (RPO ≤ 30s) e
sopravvive a persist → restore (semantica restart).

Copertura invarianti I-M9-1..I-M9-6. Isolamento M8: SAVE_PATH/USERS_FILE/
upload_dir reindirizzati a tempdir dal conftest; nessun test scrive su
backend/uploads reale.
"""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

import main
from core.file_parser import DEFAULT_UPLOAD_DIR
from core.state_manager import get_state


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(scope="module", autouse=True)
def _align_file_parser_instance(client):
    # Il lazy proxy di _shared risolve e CONGELA `file_parser` al primo accesso
    # (M6). In suite completa un modulo precedente lo risolve su una istanza
    # che poi `reset()` (per-modulo) rende orfana: le route continuano a usare
    # l'istanza congelata mentre `get_state().file_parser` ne ha una nuova.
    # Riallinea il singleton all'istanza effettivamente usata dalle route così
    # il test è indipendente dall'ordine di esecuzione. Solo test-environment.
    from api.routes.web_files import file_parser as wf_file_parser

    get_state().file_parser = wf_file_parser._get()
    yield


@pytest.fixture(scope="module", autouse=True)
def _safe_upload_dir_after_module(client):
    yield
    # a fine modulo l'upload_dir torna su un tempdir (mai backend/uploads reale)
    tmp = tempfile.mkdtemp(prefix="m9_workdir_final_")
    client.post("/api/v1/files/work-dir", json={"path": tmp})


def _custom_dir():
    return tempfile.mkdtemp(prefix="m9_workdir_custom_")


def _upload_probe(client, filename="reset_probe.txt", payload=b"m9 reset contract probe"):
    return client.post(
        "/api/v1/files/upload",
        files={"file": (filename, payload, "text/plain")},
    )


# ── I-M9-1: reset → 200 + status reset + default path ─────────────────────
def test_reset_empty_path_returns_default(client):
    custom = _custom_dir()
    client.post("/api/v1/files/work-dir", json={"path": custom})

    r = client.post("/api/v1/files/work-dir", json={"path": ""})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "reset"
    assert data["path"] == DEFAULT_UPLOAD_DIR

    r2 = client.get("/api/v1/files/work-dir")
    assert r2.status_code == 200
    assert r2.json()["path"] == DEFAULT_UPLOAD_DIR


def test_reset_whitespace_path_returns_default(client):
    custom = _custom_dir()
    client.post("/api/v1/files/work-dir", json={"path": custom})

    r = client.post("/api/v1/files/work-dir", json={"path": "   "})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "reset"
    assert data["path"] == DEFAULT_UPLOAD_DIR


# ── I-M9-2: path relativo → 400 ───────────────────────────────────────────
def test_relative_path_rejected(client):
    r = client.post("/api/v1/files/work-dir", json={"path": "relative/path"})
    assert r.status_code == 400
    assert "absolute" in r.json()["detail"]


# ── I-M9-3: path assoluto → 200 ok ────────────────────────────────────────
def test_absolute_path_sets_work_dir(client):
    custom = _custom_dir()
    r = client.post("/api/v1/files/work-dir", json={"path": custom})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["path"] == custom

    r2 = client.get("/api/v1/files/work-dir")
    assert r2.json()["path"] == custom


# ── I-M9-4 + I-M9-5: reset preserva metadata e byte fisici ────────────────
def test_reset_preserves_metadata_and_physical_bytes(client):
    custom = _custom_dir()
    client.post("/api/v1/files/work-dir", json={"path": custom})
    before = len(main.gs.file_parser.files)

    r = _upload_probe(client)
    assert r.status_code == 200
    file_id = r.json()["file_id"]
    assert len(main.gs.file_parser.files) == before + 1

    physical_before = {
        f for f in os.listdir(custom)
        if os.path.isfile(os.path.join(custom, f))
    }
    assert physical_before

    r = client.post("/api/v1/files/work-dir", json={"path": ""})
    assert r.json()["status"] == "reset"

    # I-M9-4: metadata invariati (file ancora registrato, conteggio invariato)
    assert file_id in main.gs.file_parser.files
    assert len(main.gs.file_parser.files) == before + 1

    # I-M9-5: byte fisici nel precedente upload_dir restano intatti
    filename = main.gs.file_parser.files[file_id].filename
    assert os.path.isfile(os.path.join(custom, filename))
    assert physical_before == {
        f for f in os.listdir(custom)
        if os.path.isfile(os.path.join(custom, f))
    }


# ── I-M9-6: reset → persist → restore mantiene DEFAULT_UPLOAD_DIR ─────────
def test_reset_survives_persist_restore(client):
    import json
    import time

    from core import persistence as persistence_mod

    gs = get_state()
    custom = _custom_dir()
    client.post("/api/v1/files/work-dir", json={"path": custom})
    r = client.post("/api/v1/files/work-dir", json={"path": ""})
    assert r.status_code == 200
    assert r.json()["status"] == "reset"

    # Il salvataggio è asincrono (_save_lock + thread): la persist può tornare
    # prima che la scrittura del DEFAULT sia fisicamente su disco. Retry
    # bounded finché lo stato persistito riflette il reset.
    def _persisted_upload_dir():
        with open(persistence_mod.SAVE_PATH) as fh:
            return json.load(fh).get("file_parser", {}).get("upload_dir")

    for _ in range(20):
        gs.persist(force=True)
        gs.flush(timeout=30)
        if _persisted_upload_dir() == DEFAULT_UPLOAD_DIR:
            break
        time.sleep(0.5)

    assert _persisted_upload_dir() == DEFAULT_UPLOAD_DIR

    gs.restore()
    assert gs.file_parser.upload_dir == DEFAULT_UPLOAD_DIR
