"""AEON final hardening — stress suite (Lane D, marker ``stress``).

Scenarios required by the hardening request, all running against the isolated
epoch SAVE_PATH (conftest) — the canonical ``backend/state.json`` and all
``backend/data/*`` sidecars are NEVER touched (P1 guard enforces this for the
whole session):

  * 1 ask / 100 ask / concurrent requests (app-level, TestClient)
  * concurrent mutation + save (races, torn snapshots, dirty-set)
  * repeated save/restore cycles + journal consistency
  * shutdown during persistence / invalid state (fail-closed recovery)
  * rate limiting (429 correctness + bounded memory growth)
  * oversized payloads (Content-Length guard) + untrusted uploads + traversal
  * cache pressure (module JSON cache boundedness) + memory growth (rate keys)

Run:  pytest tests/test_hardening_stress.py -m stress -s
"""

import asyncio
import importlib
import json
import os
import threading
import time

import pytest
from fastapi.testclient import TestClient

from core import persistence
from core.persistence_safety import validate_state_dict
from core.state_manager import get_state


# NOTE: the imported-module constant is NOT frozen here: the module-scoped
# conftest fixture re-points `persistence.SAVE_PATH` to a per-module epoch at
# runtime. Resolve the path at call time via `persistence.SAVE_PATH`, never
# with a collection-time snapshot.
def _save_path() -> str:
    return getattr(persistence, "SAVE_PATH", "state.json")

pytestmark = pytest.mark.stress

main = importlib.import_module("main")
_qm = persistence


def _prune_helper(*args, **kwargs):
    fn = getattr(main, "_prune_rate_hits", None)
    if fn is None:
        pytest.fail("main._prune_rate_hits missing — hardening Fix B not applied")
    return fn(*args, **kwargs)


def _clear_dirty_since(*args, **kwargs):
    fn = getattr(persistence, "_clear_dirty_since", None)
    if fn is None:
        pytest.fail("persistence._clear_dirty_since missing — hardening Fix A not applied")
    return fn(*args, **kwargs)


def _dirty_gen():
    gen = getattr(persistence, "_dirty_generation", None)
    if gen is None:
        pytest.fail("persistence._dirty_generation missing — hardening Fix A not applied")
    return gen


def _make_modules():
    s = get_state()
    return {
        "engine": s.engine, "memory": s.memory, "learning": s.learning,
        "meta": s.meta, "evaluator": s.evaluator, "budget": s.budget,
        "identity": s.identity, "state": s.state, "scanner": s.scanner,
        "file_parser": s.file_parser, "reasoning": s.reasoning,
        "simulation": s.simulation, "autonomy": s.autonomy,
        "exploration": s.exploration, "progression": s.progression,
        "communication": s.communication, "plugins": s.plugins,
        "self_model": s.self_model, "goal_manager": s.goal_manager,
        "world_model": s.world_model, "curiosity_engine": s.curiosity_engine,
        "motivation": getattr(s, "motivation", None),
        "reflection": getattr(s, "reflection", None),
        "knowledge_validation": getattr(s, "knowledge_validation", None),
        "time_engine": getattr(s, "time_engine", None),
        "experience_engine": getattr(s, "experience_engine", None),
        "stability_engine": getattr(s, "stability_engine", None),
        "maturity_engine": getattr(s, "maturity_engine", None),
        "truth_engine": getattr(s, "truth_engine", None),
        "coherence_engine": getattr(s, "coherence_engine", None),
        "language_acquisition": getattr(s, "language_acquisition", None),
        "language_state": getattr(s, "language_state", None),
        "concept_space": getattr(s, "concept_space", None),
        "internal_representation": getattr(s, "internal_representation", None),
        "multilingual_mapper": getattr(s, "multilingual_mapper", None),
        "semantic_language_engine": getattr(s, "semantic_language_engine", None),
        "language_evolution_state": getattr(s, "language_evolution_state", None),
        "symbol_memory": getattr(s, "symbol_memory", None),
        "ontology": getattr(s, "ontology", None),
        "concept_formation": getattr(s, "concept_formation", None),
        "knowledge_graph": getattr(s, "knowledge_graph", None),
        "reasoning_memory": getattr(s, "reasoning_memory", None),
        "procedural_memory": getattr(s, "procedural_memory", None),
        "adaptation_tracker": getattr(s, "adaptation_tracker", None),
        "reasoning_engine": getattr(s, "reasoning_engine", None),
        "attention": getattr(s, "attention", None),
        "simulation_engine": getattr(s, "simulation_engine", None),
        "meta_cognition": getattr(s, "meta_cognition", None),
        "value_system": getattr(s, "value_system", None),
        "goal_generator": getattr(s, "goal_generator", None),
        "decision_engine": getattr(s, "decision_engine", None),
        "creative_synthesis": getattr(s, "creative_synthesis", None),
        "social_cognition": getattr(s, "social_cognition", None),
        "narrative_identity": getattr(s, "narrative_identity", None),
        "cognitive_economy": getattr(s, "cognitive_economy", None),
        "global_workspace": getattr(s, "global_workspace", None),
        "observatory": getattr(s, "observatory", None),
        "cognitive_evolution_observatory": getattr(s, "cognitive_evolution_observatory", None),
        "lineage": getattr(s, "lineage", None),
        "bootstrap": getattr(s, "bootstrap", None),
        "capability": getattr(s, "capability", None),
        "conversation_learning": getattr(s, "conversation_learning", None),
        "episodic_memory": getattr(s, "episodic_memory", None),
        "candidate_store": getattr(s, "candidate_store", None),
        "cmc": getattr(s, "cmc", None),
        "lil_interface": getattr(s, "lil_interface", None),
        "cognitive_cycle": getattr(s, "cognitive_cycle", None),
        "knowledge_object_store": getattr(s, "knowledge_object_store", None),
        "mcrl": getattr(s, "mcrl", None),
        "document_provenance": getattr(s, "document_provenance", None),
        "abstract_reasoning_layer": getattr(s, "abstract_reasoning_layer", None),
        "cognitive_problem_solver": getattr(s, "cognitive_problem_solver", None),
        "evolution_history": getattr(s, "evolution_history", None),
        "source_continuum": getattr(s, "source_continuum", None),
        "knowledge_reuse": getattr(s, "knowledge_reuse", None),
        "behavioral_adaptation": getattr(s, "behavioral_adaptation", None),
        "evolutionary_continuity": getattr(s, "evolutionary_continuity", None),
        "cognitive_adaptation": getattr(s, "cognitive_adaptation", None),
        "reasoning_policy": getattr(s, "reasoning_policy", None),
        "strategy_exploration_policy": getattr(s, "strategy_exploration_policy", None),
        "strategy_comparison_store": getattr(s, "strategy_comparison_store", None),
    }


def _reset_save_timers(gs):
    persistence._last_full_save = 0.0
    gs._last_save_time = 0.0
    gs._last_force_save = 0.0
    persistence._dirty_modules.clear()
    persistence._module_json_cache.clear()


# ── A1. autosave MUST NEVER stop after a clean no-op (regression: lock leak) ──

def test_autosave_never_stops_after_clean_noop():
    """Persistence lock regression: persist() used to `return` on the clean
    no-op paths WITHOUT releasing _save_lock, silently killing autosave forever
    (every later persist() failed to acquire the lock)."""
    import core.state_manager as sm
    from core.persistence import is_dirty, mark_dirty

    sm._save_lock = threading.Lock()
    sm._save_done = threading.Event()
    gs = get_state()
    _reset_save_timers(gs)

    mark_dirty("knowledge_graph")
    gs.persist(force=True)
    assert gs.flush(timeout=30), "first force save must complete"
    assert not is_dirty()

    # clean state within the force window -> persist() is a no-op
    persistence._last_full_save = time.time()
    gs._last_force_save = time.time()
    gs._last_save_time = time.time()
    gs.persist()
    assert not sm._save_lock.locked(), "persist() leaked the save lock on the no-op path"

    # the NEXT dirty mutation must still save (this fails on the old code)
    persistence._last_full_save = 0.0
    gs._last_save_time = 0.0
    gs._last_force_save = 0.0
    mark_dirty("knowledge_graph")
    gs.persist(force=True)
    assert gs.flush(timeout=30), "save after clean no-op must still work"
    assert not is_dirty()
    assert os.path.exists(_save_path())


# ── A2. concurrent mutation vs save -> no torn state, no data loss ──────────

def test_concurrent_mutation_no_torn_state():
    from core.persistence import is_dirty, mark_dirty

    gs = get_state()
    _reset_save_timers(gs)
    m = _make_modules()

    stop = threading.Event()
    errors = []

    def mutator():
        i = 0
        try:
            while not stop.is_set():
                mark_dirty("evolutionary_memory")
                gs.memory.ephemeral.items.append(
                    gs.memory.ephemeral.items[-1] if gs.memory.ephemeral.items else None
                )
                i += 1
                if i >= 2000:
                    break
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=mutator) for _ in range(3)]
    for t in threads:
        t.start()

    versions = []
    try:
        for _ in range(6):
            mark_dirty("evolutionary_memory")
            persistence.save_state(**m, force_full=True)
            with open(_save_path()) as fh:
                data = json.load(fh)
            ok, _issues = validate_state_dict(data)
            assert ok, "persisted state must always validate (torn snapshot?)"
            versions.append(data["_meta"]["state_version"])
    finally:
        stop.set()
        for t in threads:
            t.join()

    assert not errors, f"mutator errors: {errors}"
    assert versions == sorted(versions), f"state_version must be monotonic: {versions}"

    # latest mutation flood is retained as dirty until a final save
    mark_dirty("*")
    persistence.save_state(**m, force_full=True)
    assert not is_dirty(), "final save must clear the full dirty set"


def test_dirty_generation_preserves_concurrent_mutation():
    from core.persistence import is_dirty, mark_dirty

    _reset_save_timers(get_state())
    mark_dirty("cmc")
    mark_dirty("knowledge_graph")
    gens = dict(_dirty_gen())
    # module mutated AFTER the snapshot was captured (during the write):
    mark_dirty("knowledge_graph")
    _clear_dirty_since(gens)
    assert "knowledge_graph" in persistence._dirty_modules, "mutated module must stay dirty"
    assert "cmc" not in persistence._dirty_modules, "unchanged module must clear"
    assert is_dirty()  # the retained module keeps the dirty contract alive
    mark_dirty("*")
    persistence.save_state(**_make_modules(), force_full=True)
    assert not is_dirty()


# ── A3. repeated save/restore cycles + journal consistency ─────────────────

def test_repeated_save_restore_journal_consistency():
    from core.persistence_safety import journal_consistency

    m = _make_modules()
    _reset_save_timers(get_state())

    last_version = 0
    for _cycle in range(15):
        persistence.mark_dirty("knowledge_graph")
        persistence.mark_dirty("self_model")
        persistence.save_state(**m, force_full=True)
        with open(_save_path()) as fh:
            data = json.load(fh)
        ok, _issues = validate_state_dict(data)
        assert ok
        assert data["_meta"]["state_version"] > last_version
        last_version = data["_meta"]["state_version"]
        jc = journal_consistency(_save_path())
        assert jc.get("known") and jc.get("ok"), f"journal out of sync: {jc}"

    # cache pressure: the JSON module cache must stay bounded, never grow with
    # the number of save cycles.
    assert len(persistence._module_json_cache) <= len(persistence._ALL_MODULE_KEYS)


# ── A4. shutdown during persistence + invalid state (fail-closed) ───────────

def test_corrupted_state_recovered_from_valid_backup():
    """Simulate a crash/torn write on the canonical: a valid backup exists, so
    recovery must activate it (never boot an empty state)."""
    from core.persistence_safety import (
        StateOutcome,
        inspect_state,
        recovery_transaction,
    )

    m = _make_modules()
    _reset_save_timers(get_state())
    persistence.mark_dirty("knowledge_graph")
    persistence.save_state(**m, force_full=True)  # -> becomes the un-corrupted state

    # move the good state aside as a "backup", then simulate the torn write
    good = open(_save_path()).read()
    os.replace(_save_path(), _save_path() + ".bak.probe")
    with open(_save_path(), "w") as fh:
        fh.write("{definitely not json")
    assert inspect_state(_save_path()).outcome == StateOutcome.CORRUPTED

    result = recovery_transaction(_save_path())
    assert result.outcome in (StateOutcome.RECOVERED, StateOutcome.VALID)
    with open(_save_path()) as fh:
        data = json.load(fh)
    ok, _issues = validate_state_dict(data)
    assert ok, "recovered state must validate"
    assert good  # original bytes were valid JSON (reference preserved)


def test_invalid_state_no_backup_is_fail_closed():
    from core.persistence_safety import (
        NoValidBackup,
        StateSchemaInvalid,
        StateValidationFailed,
        inspect_state,
        recovery_transaction,
    )

    probe = f"{_save_path()}.nobackup.probe"
    os.makedirs(os.path.dirname(probe), exist_ok=True)
    with open(probe, "w") as fh:
        fh.write("{}")
    from core.persistence_safety import StateOutcome

    assert inspect_state(probe).outcome == StateOutcome.INVALID_SCHEMA
    try:
        recovery_transaction(probe, manifest_path=probe + ".manifest.json")
    except (NoValidBackup, StateSchemaInvalid, StateValidationFailed):
        return  # fail-closed: explicit refusal, never a silent empty boot
    pytest.fail("invalid state with no backup must refuse to boot (fail-closed)")


# ── B1. rate limiting: 429 correctness ─────────────────────────────────────

class _Req:
    def __init__(self, method="POST", path="/api/v1/x"):
        self.method = method
        self.url = type("U", (), {"path": path})()
        self.client = type("C", (), {"host": "stress"})()
        self.cookies = {}
        self.headers = {}


async def _ok(request):
    return type("R", (), {"status_code": 200})()


def test_rate_limit_burst_429_correctness(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 3)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)
    main._rate_hits.clear()

    codes = []
    for _ in range(6):
        resp = asyncio.run(main.rate_limit_middleware(_Req(), _ok))
        codes.append(resp.status_code)
    assert codes == [200, 200, 200, 429, 429, 429], f"burst budget broken: {codes}"
    assert len(main._rate_hits["ip:stress"]) == 3


def test_read_paths_and_other_methods_not_budgeted(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 1)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)
    main._rate_hits.clear()

    r = asyncio.run(main.rate_limit_middleware(_Req(method="GET", path="/api/v1/me"), _ok))
    assert r.status_code == 200
    r = asyncio.run(main.rate_limit_middleware(_Req(method="POST", path="/metrics"), _ok))
    assert r.status_code == 200  # non-API path not budgeted
    assert "ip:stress" not in main._rate_hits


# ── B2. rate limiting: bounded memory growth ───────────────────────────────

def test_rate_hits_bounded_after_prune():
    cutoff = time.time() - main.RATE_WINDOW - 1
    main._rate_hits.clear()
    # 5000 anonymous IPs that stopped calling before the window -> prune-able
    for i in range(5000):
        main._rate_hits[f"ip:dead{i}"] = [cutoff]
    # recent keys that must survive a prune with FULL hit histories
    for i in range(10):
        main._rate_hits[f"ip:alive{i}"] = [time.time() - i, time.time()]

    _prune_helper(force=True)

    assert len(main._rate_hits) == 10, f"stale keys must be pruned: {len(main._rate_hits)}"
    for i in range(10):
        hits = main._rate_hits[f"ip:alive{i}"]
        assert len(hits) == 2, "recent key hit history must be untouched"


# ── C1. oversized payloads: early Content-Length guard ─────────────────────

def test_body_limit_middleware_rejects_oversized(monkeypatch):
    guard = getattr(main, "body_limit_middleware", None)
    if guard is None:
        pytest.fail("main.body_limit_middleware missing — hardening Fix B not applied")

    monkeypatch.setattr(main, "MAX_REQUEST_BYTES", 1024)
    big = _Req(method="POST", path="/api/v1/x")
    big.headers = {"content-length": "2048"}
    resp = asyncio.run(guard(big, _ok))
    assert resp.status_code == 413

    small = _Req(method="POST", path="/api/v1/x")
    small.headers = {"content-length": "512"}
    resp = asyncio.run(guard(small, _ok))
    assert resp is None, "under-limit payload must pass through to auth/rate"

    # no Content-Length (chunked/streamed) is never gated
    no_cl = _Req(method="POST", path="/api/v1/x")
    resp = asyncio.run(guard(no_cl, _ok))
    assert resp is None

    # read methods and non-API paths are not gated either
    get = _Req(method="GET", path="/api/v1/me")
    resp = asyncio.run(guard(get, _ok))
    assert resp is None
    non_api = _Req(method="POST", path="/metrics")
    resp = asyncio.run(guard(non_api, _ok))
    assert resp is None


# ── C2. untrusted uploads / path traversal ─────────────────────────────────

def test_upload_traversal_and_validation_guards():
    from core.file_parser import FileParser
    from core.security import validate_file_upload

    err = validate_file_upload("../../../../etc/passwd", 10)
    assert err, "no-extension traversal filename must be rejected"

    err = validate_file_upload("evil.exe", 10)
    assert err, ".exe must be rejected by the upload allowlist"
    err = validate_file_upload("x.txt", 10)
    assert err is None, "allowed extension must pass"

    parser = FileParser()
    info = parser.save_and_parse(b"hello harden", "../../etc/passwd.txt")
    assert info.filename == f"{info.id}.txt", "on-disk name must be uuid+ext"
    saved_path = os.path.join(parser.upload_dir, info.filename)
    assert os.path.dirname(os.path.abspath(saved_path)) == os.path.abspath(parser.upload_dir)
    assert open(saved_path, "rb").read() == b"hello harden", "uploaded bytes must round-trip"
    parser.remove_file(info.id)


# ── D1. app-level: 1 ask + 100 ask + concurrent requests + shutdown flush ──

def _ask_shape(resp):
    body = resp.json()
    for field in ("answer", "confidence", "doubt", "verdict", "knowledge_status",
                  "response_mode", "reasoning_status"):
        assert field in body, f"AskResponse missing {field}: {body.keys()}"
    assert isinstance(body.get("evidence") or [], list) or body.get("structured_answer")
    return body


def test_app_single_ask_smoke(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 10000)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 10000)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)
    main._rate_hits.clear()

    with TestClient(main.app) as client:
        r = client.post("/api/v1/ask", json={"question": "sei operativo?"})
        assert r.status_code == 200, r.text[:300]
        _ask_shape(r)


def test_app_100_ask_serial_and_shutdown_flush(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 10000)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 10000)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)
    main._rate_hits.clear()

    t0 = time.time()
    with TestClient(main.app) as client:
        for i in range(100):
            r = client.post("/api/v1/ask", json={"question": f"domanda numero {i}"})
            assert r.status_code == 200, r.text[:200]
        elapsed = time.time() - t0
        print(f"[stress] 100 serial asks: {elapsed:.2f}s ({elapsed / 100:.3f}s/ask)")

    # lifecycle exit ran the shutdown force-persist + flush: the epoch state
    # must exist, validate and be clean.
    from core.persistence import is_dirty

    assert os.path.exists(_save_path()), "shutdown flush must persist the state"
    with open(_save_path()) as fh:
        data = json.load(fh)
    ok, _issues = validate_state_dict(data)
    assert ok
    assert not is_dirty(), "shutdown save must clear the dirty set"


def test_app_concurrent_asks(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 10000)
    monkeypatch.setattr(main, "ANON_IP_RATE_LIMIT", 10000)
    monkeypatch.setattr(main, "_RATE_WORKERS", 1)
    main._rate_hits.clear()

    errors = []
    with TestClient(main.app) as client:
        def worker(wid):
            try:
                for j in range(5):
                    r = client.post("/api/v1/ask", json={"question": f"concorrente {wid}-{j}"})
                    assert r.status_code == 200, r.text[:200]
                    _ask_shape(r)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=180)
        assert not any(t.is_alive() for t in threads), "concurrent asks must finish"
    assert not errors, f"concurrent ask errors: {errors}"


# ── D2. persist-path performance profile (measure before/after) ─────────────

def test_persist_path_timing_profile():
    """Diagnostic only: prints the mean wall-time of a full persist-cycle on the
    current code state. No assertion, so it never gates the suite."""
    from core.persistence import mark_dirty

    gs = get_state()
    _reset_save_timers(gs)

    samples = []
    for i in range(10):
        mark_dirty("knowledge_graph")
        mark_dirty("evolutionary_memory")
        t0 = time.time()
        gs.persist(force=True)
        assert gs.flush(timeout=60)
        samples.append(time.time() - t0)
    samples.sort()
    mean = sum(samples) / len(samples)
    print(f"[stress] full persist cycle mean={mean * 1000:.1f}ms "
          f"p50={samples[len(samples) // 2] * 1000:.1f}ms min={samples[0] * 1000:.1f}ms")
