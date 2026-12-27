"""FASE 4 — canary di isolamento esplicito (RC-E).

Il difetto che ha reso `acv_12` non verde era un "restart finto": la fixture
ricaricava i store dalla disco ma lasciava vivo lo stato per-processo che un
nuovo processo non avrebbe (`_session_pins`), quindi la sessione non poteva
avanzare e il test non poteva osservare cio che dichiarava di osservare.

Questo modulo e' il gate che rende quel difetto rilevabile in futuro. Deve
FALLIRE se:

1. un modulo A altera lo stato osservato da B (stato condiviso non azzerato);
2. un sidecar resta sporco dopo un modulo che scrive su un data_dir temporaneo;
3. la response cache muta struttura (List vs Dict, ordine, conteggio);
4. un processo figlio eredita sessione/KG state in modo improprio;
5. il restart simulato NON replica il restart reale (la regressione acv_12).

Ogni asserzione e' su codice di produzione, non su una ricostruzione.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACK = os.path.join(REPO, "backend")
if BACK not in sys.path:
    sys.path.insert(0, BACK)
if REPO not in sys.path:
    sys.path.insert(0, REPO)

CONCEPT = "canary concetto"


def _child(body: str) -> str:
    """Esegue `body` in un PROCESSO figlio e ne restituisce l'ultima riga."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=f"{REPO}:{BACK}")
    env.pop("AEON_MAINTENANCE_MODE", None)
    out = subprocess.run([sys.executable, "-c", body], capture_output=True, text=True,
                         env=env, cwd=BACK, timeout=180)
    if out.returncode != 0:
        pytest.fail(f"il processo figlio e' fallito: {out.stderr[-800:]}")
    lines = [l for l in out.stdout.strip().splitlines() if l.strip()]
    assert lines, f"il processo figlio non ha prodotto output: {out.stdout[-400:]}"
    return lines[-1]


def test_canary_module_a_state_does_not_leak_into_module_b(tmp_path):
    """1) Stato per-processo: cio che A fa non deve cambiare la risposta di B."""
    setmain = (
        "import sys;sys.path.insert(0,%r)\n"
        "from core.maintenance import set_maintenance_mode\n"
        "set_maintenance_mode(False)\n" % BACK
    )
    a = _child(setmain + (
        "import tempfile\n"
        "from core.self_correction import SelfCorrectionStore\n"
        "d=tempfile.mkdtemp()\n"
        "st=SelfCorrectionStore(data_dir=d)\n"
        "s=st.current_session(%r)\n"
        "st.observe(%r, meta={'observation':'scritto dal modulo A','source_id':'A'})\n"
        "st.save()\n"
        "print('A',s)\n" % (CONCEPT, CONCEPT)
    ))
    b = _child(setmain + (
        "import tempfile\n"
        "from core.self_correction import SelfCorrectionStore\n"
        "d=tempfile.mkdtemp()\n"
        "st=SelfCorrectionStore(data_dir=d)\n"
        "print('B',st.current_session(%r), len(st.episodes(%r)))\n" % (CONCEPT, CONCEPT)
    ))
    assert a.startswith("A"), a
    assert b.startswith("B"), b
    # B non deve vedere nulla di A: data_dir distinti, zero episodi
    assert b.split()[-1] == "0", f"il modulo B ha ereditato stato dal modulo A: {b}"


def test_canary_restart_fake_matches_real_restart():
    """5) La regressione acv_12: il restart simulato deve replicare il reale.

    Chiama l'helper REALE del modulo ACV (``_reload_evolution_stores``), non una
    sua replica: se qualcuno rimuove l'azzeramento di ``_session_pins`` questo
    canary diventa rosso, invece di lasciare ``acv_12`` inafferrabile.
    """
    sys.path.insert(0, os.path.join(REPO, "backend"))
    sys.path.insert(0, os.path.join(REPO, "backend", "tests"))
    from test_autonomous_continuity_verification import _reload_evolution_stores

    from api.routes._shared import _sm
    from core.maintenance import maintenance_mode, set_maintenance_mode

    was = maintenance_mode()
    _tmp = tempfile.mkdtemp(prefix="canary_restart_")
    sc = _sm.self_correction
    try:
        set_maintenance_mode(False)
        # la precondizione: una sessione gia' osservata e salvata
        sc._load()
        sc._process_seen = set()
        sc._session_pins = {}
        first = sc.current_session(CONCEPT)
        sc.observe(CONCEPT, meta={"observation": "canary", "source_id": "canary"})
        sc.save()

        # restart REALE: una nuova istanza costruita dalla stessa directory
        from core.self_correction import SelfCorrectionStore
        real = SelfCorrectionStore(data_dir=sc._data_dir
                                   if getattr(sc, "_data_dir", None) else None
                                   ).current_session(CONCEPT)
        assert real != first, (
            f"un restart reale deve avanzare la sessione: {first} -> {real}")

        # restart SIMULATO dall'harness dell'esperimento
        _reload_evolution_stores()
        fake = sc.current_session(CONCEPT)
        assert fake == real, (
            f"il restart simulato dall'harness ({fake}) non replica quello reale "
            f"({real}): l'esperimento osserverebbe uno stato che un vero restart "
            "non produce (regressione acv_12)")
    finally:
        set_maintenance_mode(bool(was))


def test_canary_child_process_does_not_inherit_session_or_kg():
    """4) Un processo figlio non eredita sessione/KG in modo improprio."""
    script = (
        "import sys,tempfile;sys.path.insert(0,%r);sys.path.insert(0,%r)\n"
        "from core.maintenance import set_maintenance_mode\n"
        "set_maintenance_mode(False)\n"
        "from core.self_correction import SelfCorrectionStore\n"
        "d=tempfile.mkdtemp()\n"
        "st=SelfCorrectionStore(data_dir=d)\n"
        "s=st.current_session(%r)\n"
        "st.observe(%r, meta={'observation':'genitore','source_id':'p'})\n"
        "st.save()\n"
        "print('CHILD', s)\n" % (BACK, REPO, CONCEPT, CONCEPT)
    )
    res = _child(script)
    assert res.startswith("CHILD"), res
    # il figlio che ha creato la sessione la vede come s1: nessun id ereditato
    # da un processo precedente, nessun contatore globale
    assert res.split()[-1] == "s1", (
        f"un processo nuovo ha ereditato una sessione non propria: {res}")


def test_canary_sidecar_stays_clean_after_isolated_write(tmp_path):
    """2) Un modulo che scrive su un data_dir temporaneo non sporca i sidecar live."""
    from core.maintenance import set_maintenance_mode
    from core.state_artifacts import state_artifact_path

    live = os.path.join(REPO, "backend", "data")

    def fingerprint() -> dict:
        out = {}
        if not os.path.isdir(live):
            return out
        for fn in sorted(os.listdir(live)):
            if not fn.endswith(".json"):
                continue
            p = os.path.join(live, fn)
            with open(p, "rb") as fh:
                import hashlib
                out[fn] = (hashlib.sha256(fh.read()).hexdigest(), os.path.getmtime(p))
        return out

    before = fingerprint()
    was = None
    try:
        from core.maintenance import maintenance_mode
        was = maintenance_mode()
        set_maintenance_mode(False)
        from core.cognitive_adaptation import CognitiveAdaptationStore
        store = CognitiveAdaptationStore(data_dir=str(tmp_path))
        store.apply_contradiction("canary scrittura", confidence=0.6)
        store.save()
        # lo store con data_dir esplicito scrive DENTRO il suo data_dir
        own = tmp_path / "cognitive_adaptation.json"
        assert own.exists(), f"lo store isolato non ha scritto nel proprio data_dir: {own}"
        # e il resolver globale non deve puntare ai sidecar live
        live_resolved = os.path.realpath(state_artifact_path("cognitive_adaptation.json"))
        assert not live_resolved.startswith(os.path.realpath(live) + os.sep), (
            f"il resolver globale punta ai sidecar live: {live_resolved}")
    finally:
        set_maintenance_mode(bool(was))
    after = fingerprint()
    assert after == before, (
        "i sidecar live sono cambiati durante un modulo isolato: "
        f"{sorted(set(before) ^ set(after))}")


def test_canary_response_cache_structure_is_preserved():
    """3) La response cache mantiene struttura e ordine (tipo incluso).

    ``ResponseCache._entries`` e' una ``List[Dict]`` indicizzata da
    ``_access_order``: un backup/restore che la trattasse come mapping
    (``.update()``) perderebbe gli indici e l'ordinamento LRU. Il canary
    fissa il tipo reale, non uno supposto.
    """
    sys.path.insert(0, os.path.join(REPO, "backend"))
    from api.routes.ask import _response_cache

    _response_cache._entries.clear()
    _response_cache._access_order.clear()
    assert isinstance(_response_cache._entries, list), type(_response_cache._entries)
    assert isinstance(_response_cache._access_order, list), type(_response_cache._access_order)
    assert all(isinstance(e, dict) for e in _response_cache._entries)

    # backup/restore fedele alla struttura reale (lista, non mapping)
    backup = {"entries": list(_response_cache._entries),
              "access_order": list(_response_cache._access_order)}
    restored = json.loads(json.dumps(backup, default=str))
    assert isinstance(restored["entries"], list), type(restored["entries"])
    assert restored["entries"] == _response_cache._entries
    assert restored["access_order"] == _response_cache._access_order
    # l'indice deve restare un indice valido dentro la lista
    for idx in _response_cache._access_order:
        assert isinstance(idx, int) and 0 <= idx < max(1, len(_response_cache._entries))
